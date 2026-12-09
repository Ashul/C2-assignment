import json
import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import audit
from app.auth.keystore import revoke, seed_keystore
from app.auth.middleware import ApiKeyMiddleware
from app.auth.resolver import AuthError, resolve_team


def test_valid_keys(env):
    seed_keystore()
    assert resolve_team("hr_key").team == "hr"
    assert resolve_team("finance_key").team == "finance"
    assert resolve_team("general_key").team == "general"


@pytest.mark.parametrize("k", [None, "", "random", "revoked_key", "HR_KEY", " hr_key"])
def test_bad_keys(env, k):
    seed_keystore()
    with pytest.raises(AuthError):
        resolve_team(k)


def test_revocation(env):
    seed_keystore()
    assert revoke("hr")
    with pytest.raises(AuthError):
        resolve_team("hr_key")


def test_keystore_has_no_plaintext(env):
    seed_keystore()
    raw = (env / "keystore.json").read_text()
    for k in ("hr_key", "finance_key", "general_key", "revoked_key"):
        assert k not in raw
    assert all(re.fullmatch(r"[0-9a-f]{64}", r["hash"]) for r in json.loads(raw))


def test_audit_lines(env):
    audit.log_event("none", "none", "ask", "q", "unauthorized")
    audit.log_event("hr", "hr", "search_knowledge", "annual leave", "ok")
    lines = [json.loads(x) for x in (env / "logs" / "audit.jsonl").read_text().splitlines()]
    assert lines[0]["team"] == "none"
    for rec in lines:
        assert {"ts", "team", "tool", "query_sha256", "query_len", "outcome", "key_id"} <= rec.keys()
        assert "query" not in rec
    assert "hr_key" not in (env / "logs" / "audit.jsonl").read_text()
def test_audit_hashes_query(env):
    secret = "my password is hunter2-SECRET"
    audit.log_event("hr", "hr", "ask", secret, "ok")
    raw = (env / "logs" / "audit.jsonl").read_text()
    rec = json.loads(raw)
    assert "hunter2" not in raw and "password" not in raw
    assert rec["query_len"] == len(secret)
    assert re.fullmatch(r"[0-9a-f]{16}", rec["query_sha256"])


def test_asgi_middleware_401(env):
    seed_keystore()
    inner = FastAPI()

    @inner.post("/mcp")
    def mcp():
        return {"ok": True}

    c = TestClient(ApiKeyMiddleware(inner))
    assert c.post("/mcp").status_code == 401
    assert c.post("/mcp", headers={"X-API-Key": "nope"}).status_code == 401
    assert c.post("/mcp", headers={"X-API-Key": "revoked_key"}).status_code == 401
    assert c.post("/mcp", headers={"X-API-Key": "hr_key"}).status_code == 200
    log = (env / "logs" / "audit.jsonl").read_text()
    assert "revoked_key" not in log and log.count("unauthorized") == 3
