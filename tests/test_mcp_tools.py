import json
import time

import pytest

from app.auth.keystore import seed_keystore
from app.auth.resolver import AuthError
from app.mcp_server import tools

HR, FIN, GEN = "hr_key", "finance_key", "general_key"


@pytest.fixture
def ix(stub_index):
    seed_keystore()
    return stub_index


def test_list_sources_counts(ix):
    g, f, h = (tools.list_sources(k)["sources"] for k in (GEN, FIN, HR))
    assert (len(g), len(f), len(h)) == (5, 8, 8)
    assert [d["version"] for d in h if d["doc_id"] == "hr-leave-policy"] == ["2.0"]
    blob = json.dumps(g)
    assert "Salary" not in blob and "Leave" not in blob and "Expense" not in blob


def test_not_found_identical(ix):
    a = tools.get_document_section(FIN, "hr-salary-bands", "band-structure")
    b = tools.get_document_section(FIN, "made-up-doc", "x")
    c = tools.get_document_section(GEN, "hr-salary-bands", "band-structure")
    d = tools.get_document_section(HR, "hr-salary-bands", "nonexistent-section")
    assert json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True) == json.dumps(c, sort_keys=True)
    assert json.dumps(a) == json.dumps(d) == json.dumps(tools.NOT_FOUND)
    assert tools.get_document_section(HR, "hr-salary-bands", "band-structure")["found"] is True


def test_section_lookup_forms(ix):
    r = tools.get_document_section(GEN, "all-employee-handbook", "19.3")
    assert r["found"] and r["subsection"] == "19.3" and "Employee Handbook" in r["label"]
    assert tools.get_document_section(GEN, "all-incident-runbook", "Response Times")["found"]
    assert "24" in tools.get_document_section(HR, "hr-leave-policy", "annual-leave")["text"]


def test_search_not_found_has_no_hr_leak(ix):
    r = tools.search_knowledge(FIN, "salary bands Band C 90,000")
    s = json.dumps(r)
    assert "hr-" not in s and "Salary Bands" not in s and "130,000" not in s
    assert all(x["doc_id"].startswith("all-") or x["doc_id"].startswith("finance-")
               for x in r.get("results", []))


def test_search_found(ix):
    r = tools.search_knowledge(HR, "annual leave days")
    assert r["found"] and r["results"][0]["doc_id"] == "hr-leave-policy"


@pytest.mark.parametrize("key", [None, "", "bad", "revoked_key"])
def test_every_tool_requires_valid_key(ix, key):
    for call in (lambda: tools.search_knowledge(key, "x"), lambda: tools.get_document_section(key, "a", "b"),
                 lambda: tools.list_sources(key)):
        with pytest.raises(AuthError):
            call()


def test_audit_per_call_no_content(ix):
    tools.list_sources(GEN)
    tools.get_document_section(FIN, "hr-salary-bands", "band-structure")
    try:
        tools.list_sources("bad")
    except AuthError:
        pass
    log = (ix / "logs" / "audit.jsonl").read_text()
    rows = [json.loads(x) for x in log.splitlines()]
    assert [r["outcome"] for r in rows] == ["ok", "not_found", "unauthorized"]
    assert "90,000" not in log and "general_key" not in log and "finance_key" not in log


def test_latency_floor(ix, monkeypatch):
    monkeypatch.setenv("NOT_FOUND_MIN_MS", "50")
    from app.config import get_settings
    get_settings.cache_clear()
    t = time.perf_counter()
    tools.get_document_section(FIN, "hr-salary-bands", "band-structure")
    assert time.perf_counter() - t >= 0.05
