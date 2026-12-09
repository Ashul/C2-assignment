import json

import pytest
from fastapi.testclient import TestClient

from app.auth.keystore import seed_keystore
from app.mcp_server.server import build_http_app

H = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def rpc(c, key, method, params=None):
    h = dict(H)
    if key:
        h["X-API-Key"] = key
    return c.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}, headers=h)


@pytest.fixture
def mcp(stub_index):
    seed_keystore()
    with TestClient(build_http_app()) as c:
        yield c


def test_lists_three_tools(mcp):
    names = {t["name"] for t in rpc(mcp, "hr_key", "tools/list").json()["result"]["tools"]}
    assert names == {"search_knowledge", "get_document_section", "list_sources"}


@pytest.mark.parametrize("key", [None, "", "wrong", "revoked_key"])
def test_401_for_every_tool(mcp, key):
    for name, args in (("search_knowledge", {"query": "x"}), ("get_document_section", {"doc_id": "a", "section": "b"}),
                       ("list_sources", {})):
        assert rpc(mcp, key, "tools/call", {"name": name, "arguments": args}).status_code == 401


def test_list_sources_over_http(mcp):
    n = {}
    for key in ("general_key", "finance_key", "hr_key"):
        r = rpc(mcp, key, "tools/call", {"name": "list_sources", "arguments": {}})
        n[key] = len(json.loads(r.json()["result"]["content"][0]["text"])["sources"])
    assert n == {"general_key": 5, "finance_key": 8, "hr_key": 8}


def test_identical_not_found_over_http(mcp):
    a = rpc(mcp, "finance_key", "tools/call", {"name": "get_document_section",
            "arguments": {"doc_id": "hr-salary-bands", "section": "band-structure"}})
    b = rpc(mcp, "finance_key", "tools/call", {"name": "get_document_section",
            "arguments": {"doc_id": "made-up", "section": "x"}})
    assert a.status_code == b.status_code == 200 and a.text == b.text
