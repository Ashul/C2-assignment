"""BM25 over chunks.jsonl, one index per allowed scope so a team never scores restricted chunks."""
import json
import re
from pathlib import Path

from rank_bm25 import BM25Okapi

from app.config import get_settings
from app.ingest.indexer import index_text
from app.retrieval.scope import allowed_teams

STOP = set("""a an the of to in on at for and or is are was were be do does did how what when where who which
can i my me we our you your it its this that with by from as if not no there any""".split())

_cache: dict = {}


def tokenize(s: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", s.lower()) if t not in STOP]


def _load_chunks() -> list[dict]:
    p = Path(get_settings().index_dir) / "chunks.jsonl"
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line]


def reset_cache() -> None:
    _cache.clear()


def _index(team: str, include_superseded: bool):
    key = (get_settings().index_dir, team, include_superseded)
    if key not in _cache:
        allowed = set(allowed_teams(team))
        # Filter happens here, before BM25 statistics are computed.
        chunks = [c for c in _load_chunks()
                  if c["team"] in allowed and (include_superseded or not c["superseded"])]
        from app.ingest.chunker import Chunk
        corpus = [tokenize(index_text(Chunk(**c))) for c in chunks]
        _cache[key] = (chunks, BM25Okapi(corpus) if corpus else None)
    return _cache[key]


def bm25_search(team: str, query: str, n: int, include_superseded: bool = False) -> list[dict]:
    chunks, bm = _index(team, include_superseded)
    if bm is None:
        return []
    scores = bm.get_scores(tokenize(query))
    order = sorted(range(len(chunks)), key=lambda i: scores[i], reverse=True)[:n]
    return [{"id": chunks[i]["chunk_id"], "bm25": float(scores[i]), "chunk": chunks[i]}
            for i in order if scores[i] > 0]
