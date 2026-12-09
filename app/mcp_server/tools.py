"""MCP tool logic as plain functions (so tests and the eval call them directly).

Every tool resolves the team from the API key via resolve_team. A restricted, missing or
made-up document is indistinguishable: same payload, same code path, same latency floor.
"""
import time

from app import audit
from app.auth.resolver import AuthError, resolve_team
from app.config import get_settings
from app.retrieval import store
from app.retrieval.citation import citation_dict, hit_citation
from app.retrieval.hybrid import search

NOT_FOUND = {"found": False, "message": "Not found."}
SEARCH_NOT_FOUND = {"found": False, "results": [], "message": "Not found."}
MAX_QUERY = 1000


def _floor(start: float) -> None:
    """Pad the call to a minimum duration so found/not-found timing differs by noise only."""
    remain = get_settings().not_found_min_ms / 1000.0 - (time.perf_counter() - start)
    if remain > 0:
        time.sleep(remain)


def _auth(api_key, tool: str, query: str = ""):
    try:
        return resolve_team(api_key)
    except AuthError:
        audit.log_event("none", "none", tool, query, "unauthorized")
        raise


def search_knowledge(api_key: str | None, query: str, k: int = 5) -> dict:
    p = _auth(api_key, "search_knowledge", query)
    start = time.perf_counter()
    try:
        k = max(1, min(int(k), 10))
        hits = search(p.team, (query or "")[:MAX_QUERY], k=k) if (query or "").strip() else []
    except Exception:
        audit.log_event(p.team, p.key_id, "search_knowledge", query, "error")
        raise
    if not hits:
        _floor(start)
        audit.log_event(p.team, p.key_id, "search_knowledge", query, "not_found")
        return dict(SEARCH_NOT_FOUND)
    audit.log_event(p.team, p.key_id, "search_knowledge", query, "ok")
    return {"found": True, "results": [
        {**hit_citation(h), "text": h.text, "score": round(h.score, 5)} for h in hits]}


def _match(chunk: dict, wanted: str) -> bool:
    m = chunk["meta"]
    w = wanted.strip().lower()
    slug = chunk["id"].split("#", 1)[1].lower()
    return w in (slug, m["subsection"].lower(), m["section"].lower()) or (
        bool(m["subsection"]) and w == m["section"].lower().split(" ", 1)[-1])


def get_document_section(api_key: str | None, doc_id: str, section: str) -> dict:
    p = _auth(api_key, "get_document_section", f"{doc_id}/{section}")
    start = time.perf_counter()
    result = None
    try:
        # Team filter is part of the query; restricted docs simply do not exist for this key.
        for c in store.get_chunks(p.team, str(doc_id)[:200]):
            if _match(c, str(section)[:200]):
                m = c["meta"]
                result = {"found": True, **citation_dict(m["doc_id"], m["title"], m["version"],
                          m["section"], m["subsection"], m.get("chapter", "")), "text": c["text"]}
                break
    except Exception:
        audit.log_event(p.team, p.key_id, "get_document_section", f"{doc_id}/{section}", "error")
        raise
    _floor(start)
    audit.log_event(p.team, p.key_id, "get_document_section", f"{doc_id}/{section}",
                    "ok" if result else "not_found")
    return result or dict(NOT_FOUND)


def visible_sources(team: str) -> list[dict]:
    """Current documents visible to a team. Superseded versions are excluded by the store filter."""
    seen = {}
    for m in store.all_visible_metadata(team):
        seen[(m["doc_id"], m["version"])] = {
            "doc_id": m["doc_id"], "title": m["title"], "version": m["version"], "date": m["date"],
            "team": m["team"], "status": "current"}
    return sorted(seen.values(), key=lambda d: d["title"])


def list_sources(api_key: str | None) -> dict:
    p = _auth(api_key, "list_sources")
    docs = [{k: d[k] for k in ("doc_id", "title", "version", "date")} for d in visible_sources(p.team)]
    audit.log_event(p.team, p.key_id, "list_sources", "", "ok")
    return {"sources": docs}
