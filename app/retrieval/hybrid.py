"""Hybrid retrieval: filtered vector + BM25, reciprocal-rank fusion, light rerank, threshold."""
from dataclasses import dataclass, field

from app.config import get_settings
from app.retrieval import bm25 as bm25_mod
from app.retrieval import store

RRF_K = 60
CANDIDATES = 30


@dataclass
class Hit:
    chunk_id: str
    doc_id: str
    version: str
    title: str
    team: str
    section: str
    subsection: str
    chapter: str
    text: str
    vector_sim: float = 0.0
    bm25: float = 0.0
    score: float = 0.0
    meta: dict = field(default_factory=dict)


def _rerank_boost(query: str, h: Hit) -> float:
    """Small boost for query terms found in the title/section heading."""
    q = set(bm25_mod.tokenize(query))
    if not q:
        return 0.0
    head = set(bm25_mod.tokenize(f"{h.title} {h.section}"))
    return 0.006 * len(q & head) / len(q)


def search(team: str, query: str, k: int | None = None, include_superseded: bool = False,
           threshold: bool = True, embedder=None) -> list[Hit]:
    s = get_settings()
    k = k or s.top_k
    vec = store.vector_search(team, query, CANDIDATES, include_superseded, embedder)
    bm = bm25_mod.bm25_search(team, query, CANDIDATES, include_superseded)
    hits: dict[str, Hit] = {}
    for rank, v in enumerate(vec):
        m = v["meta"]
        hits[v["id"]] = Hit(
            chunk_id=v["id"], doc_id=m["doc_id"], version=m["version"], title=m["title"],
            team=m["team"], section=m["section"], subsection=m["subsection"],
            chapter=m.get("chapter", ""), text=v["text"], vector_sim=v["sim"], meta=m)
        hits[v["id"]].score += 1.0 / (RRF_K + rank + 1)
    for rank, b in enumerate(bm):
        c = b["chunk"]
        h = hits.get(b["id"])
        if h is None:
            h = hits[b["id"]] = Hit(
                chunk_id=c["chunk_id"], doc_id=c["doc_id"], version=c["version"], title=c["title"],
                team=c["team"], section=c["section"], subsection=c["subsection"],
                chapter=c["chapter"], text=c["text"], meta=c)
        h.bm25 = b["bm25"]
        h.score += 1.0 / (RRF_K + rank + 1)
    ranked = list(hits.values())
    if s.rerank:
        for h in ranked:
            h.score += _rerank_boost(query, h)
    ranked.sort(key=lambda h: h.score, reverse=True)
    top = ranked[:k]
    if threshold and not passes_threshold(top):
        return []
    return top


def passes_threshold(hits: list[Hit]) -> bool:
    s = get_settings()
    return any(h.vector_sim >= s.min_vector_sim or h.bm25 >= s.min_bm25 for h in hits)
