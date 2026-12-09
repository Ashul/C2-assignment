"""Chroma access. Every query carries the team/superseded filter inside the query itself."""
from app import llm
from app.config import get_settings
from app.ingest.indexer import COLLECTION, get_client
from app.retrieval.scope import allowed_teams

_col = None
_col_dir = None


def collection():
    global _col, _col_dir
    d = get_settings().index_dir
    if _col is None or _col_dir != d:
        _col = get_client(d).get_collection(COLLECTION)
        _col_dir = d
    return _col


def reset_cache() -> None:
    global _col, _col_dir
    _col = _col_dir = None


def team_where(team: str, include_superseded: bool = False, extra: list[dict] | None = None) -> dict:
    clauses: list[dict] = [{"team": {"$in": allowed_teams(team)}}]
    if not include_superseded:
        clauses.append({"superseded": False})
    clauses.extend(extra or [])
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


def vector_search(team: str, query: str, n: int, include_superseded: bool = False,
                  embedder=None) -> list[dict]:
    """Filtered nearest-neighbour search. Returns dicts with id, sim, text and metadata."""
    emb = (embedder or llm.embed_query)(query)
    col = collection()
    n = min(n, col.count())
    res = col.query(query_embeddings=[emb], n_results=n,
                    where=team_where(team, include_superseded),
                    include=["documents", "metadatas", "distances"])
    out = []
    for i, cid in enumerate(res["ids"][0]):
        out.append({"id": cid, "sim": 1.0 - float(res["distances"][0][i]),
                    "text": res["documents"][0][i], "meta": res["metadatas"][0][i]})
    return out


def get_chunks(team: str, doc_id: str, include_superseded: bool = False) -> list[dict]:
    res = collection().get(where=team_where(team, include_superseded, [{"doc_id": doc_id}]),
                           include=["documents", "metadatas"])
    return [{"id": res["ids"][i], "text": res["documents"][i], "meta": res["metadatas"][i]}
            for i in range(len(res["ids"]))]


def all_visible_metadata(team: str, include_superseded: bool = False) -> list[dict]:
    res = collection().get(where=team_where(team, include_superseded), include=["metadatas"])
    return res["metadatas"]
