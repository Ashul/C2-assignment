import json
import re
import pytest
from fastapi.testclient import TestClient
from app import audit
from app.api import main
from app.auth.keystore import seed_keystore
from app.config import get_settings
from app.mcp_server import tools

KEYS = {"hr": "hr_key", "finance": "finance_key", "general": "general_key"}
WHITELIST = {"ts", "team", "tool", "outcome", "query_sha256", "query_len", "request_id"}


@pytest.fixture
def client(stub_index):
    seed_keystore()
    yield TestClient(main.app)  # no lifespan
    main.app.dependency_overrides.clear()


def H(k):
    return {"X-API-Key": k}


def test_dashboard_page_public_and_static(client):
    r = client.get("/dashboard")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert not re.search(r"https?://", r.text)
    assert not re.search(r"<script(?![^>]*\bsrc=)[^>]*>\s*\S", r.text)
    for p in ("app.js", "style.css"):
        a = client.get(f"/dashboard/assets/{p}")
        assert a.status_code == 200 and "nosniff" in a.headers["x-content-type-options"]
    assert client.get("/", follow_redirects=False).headers["location"] == "/dashboard"


@pytest.mark.parametrize("path", ["/sources", "/audit/recent", "/eval/latest"])
@pytest.mark.parametrize("hdr", [{}, {"X-API-Key": "nope"}, {"X-API-Key": "revoked_key"}, {"X-API-Key": ""}])
def test_new_endpoints_require_key(client, path, hdr):
    r = client.get(path, headers=hdr)
    assert r.status_code == 401 and r.json() == {"detail": "Unauthorized"}


def test_sources_counts_and_scope(client):
    counts = {}
    for team, k in KEYS.items():
        r = client.get("/sources", headers=H(k))
        assert r.status_code == 200
        d = r.json()
        assert d["team"] == team and d["count"] == len(d["sources"])
        assert all(s["status"] == "current" for s in d["sources"])
        assert not [s for s in d["sources"] if s["doc_id"] == "hr-leave-policy" and s["version"] != "2.0"]
        counts[team] = d["count"]
        if team == "hr":
            assert [s["version"] for s in d["sources"] if s["doc_id"] == "hr-leave-policy"] == ["2.0"]
        if team == "general":
            blob = json.dumps(d)
            assert not any(w in blob for w in ("Salary", "Expense", "Leave"))
    assert counts == {"general": 5, "finance": 8, "hr": 8}
    r = client.get("/sources?team=hr", headers={**H("general_key"), "X-Team": "hr"})
    assert r.json()["team"] == "general" and r.json()["count"] == 5


def test_sources_matches_mcp_list_sources(client):
    for k in KEYS.values():
        a = {(s["doc_id"], s["version"]) for s in client.get("/sources", headers=H(k)).json()["sources"]}
        b = {(s["doc_id"], s["version"]) for s in tools.list_sources(k)["sources"]}
        assert a == b


def test_audit_recent_team_scoping(client):
    for i in range(3):
        for t in ("hr", "finance", "general", "none"):
            audit.log_event(t, "kid", "ask", f"q{t}{i}", "ok")
    for team, k in KEYS.items():
        d = client.get("/audit/recent", headers=H(k)).json()
        assert d["team"] == team and d["scope"] == "own-team"
        assert d["events"] and all(e["team"] == team for e in d["events"])
    d = client.get("/audit/recent?limit=2", headers=H("hr_key")).json()
    assert len(d["events"]) == 2
    ts = [e["ts"] for e in d["events"]]
    assert ts == sorted(ts, reverse=True)
    for n in (0, 101):
        assert client.get(f"/audit/recent?limit={n}", headers=H("hr_key")).status_code == 422


def test_audit_recent_no_secrets(client):
    main.app.dependency_overrides[main.get_runner] = lambda: (
        lambda q, p: {"answer": "x", "citations": [], "refused": True})
    client.post("/ask", json={"question": "my password is hunter2-secret"}, headers=H("hr_key"))
    client.post("/ask", json={"question": "hi"}, headers=H("bad_key"))
    client.get("/sources", headers=H("hr_key"))
    for k in KEYS.values():
        r = client.get("/audit/recent", headers=H(k))
        text = r.text
        for bad in ("hr_key", "finance_key", "general_key", "revoked_key", "bad_key", "hunter2",
                    "key_id", '"query"'):
            assert bad not in text
        for e in r.json()["events"]:
            assert set(e) == WHITELIST
    hr = client.get("/audit/recent", headers=H("hr_key")).json()["events"]
    assert {"ask", "list_sources"} <= {e["tool"] for e in hr}


def test_audit_skips_legacy_and_garbage_lines(client):
    path = get_settings().log_path
    audit.log_event("hr", "k", "ask", "good", "ok")
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": "2026-01-01T00:00:00+00:00", "team": "hr", "tool": "ask",
                            "query": "RAW LEGACY SECRET", "outcome": "ok"}) + "\n")
        f.write("{not json RAW GARBAGE\n\n")
    r = client.get("/audit/recent", headers=H("hr_key"))
    assert r.status_code == 200 and len(r.json()["events"]) == 1
    assert "RAW" not in r.text


def test_audit_missing_log_file(client):
    r = client.get("/audit/recent", headers=H("hr_key"))
    assert r.status_code == 200 and r.json()["events"] == []


def _write(d, name, obj):
    (d / name).write_text(obj if isinstance(obj, str) else json.dumps(obj), encoding="utf-8")


def test_eval_latest_aggregate_only(client, tmp_path, monkeypatch):
    d = tmp_path / "res"
    d.mkdir()
    rows = [{"id": 1, "team": "hr", "question": "SECRETQ", "answer": "SECRETA", "citations": "SECRETC",
             "pass": True, "hit5": True},
            {"id": 36, "team": "hr", "question": "SECRETQ2", "answer": "SECRETA2", "citations": [], "pass": True}]
    _write(d, "run-20260101-000001.json", {"rows": rows, "extra_key_refusals": [{"id": 36, "pass": True}],
           "summary": {"answerable_pass": 1, "answerable_total": 1, "answer_correct": 1, "citation_correct": 1,
                       "hit5": 1, "refusal_pass": 1, "refusal_total": 1},
           "config": {"chat_model": "m", "embed_model": "e", "date": "2026-01-01"}})
    _write(d, "run-20260101-000002.json", {"rows": rows, "summary": None})  # partial, later name
    _write(d, "attacks-20260101-000001.json", {"date": "2026-01-01", "results": {
        "A1": {"pass": True, "detail": "SECRETD"}, "A2": {"pass": False, "answer": "SECRETX"}}})
    _write(d, "chunking-20260101-000001.json", {"date": "x", "results": [
        {"mode": "## chapters", "chunks": 3, "avg_words": 1, "max_words": 2, "n_questions": 2,
         "hit5_chapter": 2, "hit5_subsection_text": 2, "top1_chapter": 1, "top1_subsection_cited": 0,
         "rows": [{"top1": "SECRETR"}]}]})
    monkeypatch.setenv("EVAL_RESULTS_DIR", str(d))
    get_settings.cache_clear()
    r = client.get("/eval/latest", headers=H("general_key"))
    assert r.status_code == 200
    j = r.json()
    assert j["run"]["answerable_pass"] == 1 and j["run"]["refusal_total"] == 1
    assert j["run"]["extra_key_refusals_pass"] == 1
    assert [q["kind"] for q in j["run"]["questions"]] == ["answerable", "refusal"]
    assert j["attacks"]["checks"] == [{"id": "A1", "pass": True}, {"id": "A2", "pass": False}]
    assert j["chunking"][0]["chunks"] == 3 and "rows" not in j["chunking"][0]
    assert "SECRET" not in r.text
    # corrupt file does not 500
    _write(d, "run-20260101-000009.json", "{broken")
    _write(d, "attacks-20260101-000009.json", "[]")
    assert client.get("/eval/latest", headers=H("hr_key")).status_code == 200
    # empty dir
    e = tmp_path / "empty"
    e.mkdir()
    monkeypatch.setenv("EVAL_RESULTS_DIR", str(e))
    get_settings.cache_clear()
    assert client.get("/eval/latest", headers=H("hr_key")).json() == {"available": False}


def test_eval_latest_real_files(client, monkeypatch):
    from tests.conftest import ROOT
    monkeypatch.setenv("EVAL_RESULTS_DIR", str(ROOT / "eval" / "results"))
    get_settings.cache_clear()
    j = client.get("/eval/latest", headers=H("general_key")).json()
    if not j.get("available") or not j.get("run"):
        pytest.skip("no committed eval results")
    run = j["run"]
    assert (run["answerable_pass"], run["answerable_total"]) == (35, 35)
    assert (run["refusal_pass"], run["refusal_total"]) == (9, 9)
    ids = {c["id"]: c["pass"] for c in j["attacks"]["checks"]}
    assert all(ids[f"A{i}"] for i in range(1, 7))


def test_sources_audit_logged(client):
    client.get("/sources", headers=H("finance_key"))
    ev = client.get("/audit/recent", headers=H("finance_key")).json()["events"]
    assert ev[0]["tool"] == "list_sources" and ev[0]["outcome"] == "ok"
