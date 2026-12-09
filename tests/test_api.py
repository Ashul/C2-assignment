import json

import pytest
from fastapi.testclient import TestClient

from app.agent.prompts import REFUSAL
from app.api import main
from app.auth.keystore import seed_keystore
from app.llm import LLMUnavailable


@pytest.fixture
def client(env):
    seed_keystore()
    seen = []

    def runner(q, principal):
        seen.append((q, principal.team))
        return {"answer": "24 days", "citations": [{"doc_id": "d", "title": "Leave Policy", "version": "2.0",
                "section": "Annual Leave", "subsection": "", "label": "Leave Policy - Annual Leave"}],
                "refused": False}

    main.app.dependency_overrides[main.get_runner] = lambda: runner
    c = TestClient(main.app)  # no lifespan: index is not needed with a stub agent
    c.seen = seen
    yield c
    main.app.dependency_overrides.clear()


Q = {"question": "How many days of annual leave?"}


@pytest.mark.parametrize("hdr", [{}, {"X-API-Key": "nope"}, {"X-API-Key": "revoked_key"}, {"X-API-Key": ""}])
def test_401(client, hdr):
    r = client.post("/ask", json=Q, headers=hdr)
    assert r.status_code == 401 and r.json() == {"detail": "Unauthorized"}


def test_valid_and_team_ignored_from_body(client):
    r = client.post("/ask", json={**Q, "team": "hr"}, headers={"X-API-Key": "general_key"})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"answer", "citations", "refused"} and body["citations"][0]["section"] == "Annual Leave"
    assert client.seen[-1][1] == "general"


def test_validation(client):
    assert client.post("/ask", json={"question": ""}, headers={"X-API-Key": "hr_key"}).status_code == 422


def test_healthz_open(client):
    assert client.get("/healthz").json() == {"status": "ok"}


def test_llm_down_503(env):
    seed_keystore()

    def runner(q, p):
        raise LLMUnavailable("down")

    main.app.dependency_overrides[main.get_runner] = lambda: runner
    try:
        c = TestClient(main.app)
        r = c.post("/ask", json=Q, headers={"X-API-Key": "hr_key"})
        assert r.status_code == 503 and r.json() == {"detail": "LLM backend unavailable"}
        assert json.loads((env / "logs" / "audit.jsonl").read_text().splitlines()[-1])["outcome"] == "error"
    finally:
        main.app.dependency_overrides.clear()


def test_audit_has_no_key(client, env):
    client.post("/ask", json=Q, headers={"X-API-Key": "hr_key"})
    client.post("/ask", json=Q, headers={"X-API-Key": "bad_key_123"})
    log = (env / "logs" / "audit.jsonl").read_text()
    assert "hr_key" not in log and "bad_key_123" not in log
