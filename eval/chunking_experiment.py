"""Chunking experiment on the Employee Handbook: whole '##' chapters vs '###' subsections.

Runs Q15-35 (handbook-answerable) with the same embedder, BM25 and RRF in both settings.
Uses a throwaway in-memory index; the production index is not touched.

usage: python -m eval.chunking_experiment
"""
import json
import time
from datetime import datetime
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi

from app import llm
from app.config import get_settings
from app.ingest.chunker import chunk_all
from app.ingest.indexer import index_text
from app.ingest.parser import load_documents
from app.retrieval.bm25 import tokenize
from eval.questions import HB, QUESTIONS

RESULTS = Path(__file__).parent / "results"
RRF_K = 60


def expected_for(q) -> list[list[str]]:
    """Handbook subsection numbers per citation group (non-handbook alternatives are ignored here)."""
    groups = []
    for g in q.cite:
        subs = [t for d, t in g if d == HB]
        if subs:
            groups.append(subs)
    return groups


def build(mode: str):
    docs = [d for d in load_documents(get_settings().data_dir) if d.meta.doc_id == HB]
    chunks = chunk_all(docs, mode=mode)
    texts = [index_text(c) for c in chunks]
    emb = np.array(llm.embed_documents(texts))
    emb /= np.linalg.norm(emb, axis=1, keepdims=True)
    return chunks, emb, BM25Okapi([tokenize(t) for t in texts])


def search_mode(idx, query: str, k: int = 5):
    chunks, emb, bm = idx
    qv = np.array(llm.embed_query(query))
    qv /= np.linalg.norm(qv)
    sims = emb @ qv
    vec_rank = np.argsort(-sims)[:30]
    bm_scores = bm.get_scores(tokenize(query))
    bm_rank = [i for i in np.argsort(-bm_scores)[:30] if bm_scores[i] > 0]
    score: dict[int, float] = {}
    for r, i in enumerate(vec_rank):
        score[i] = score.get(i, 0) + 1 / (RRF_K + r + 1)
    for r, i in enumerate(bm_rank):
        score[i] = score.get(i, 0) + 1 / (RRF_K + r + 1)
    qt = set(tokenize(query))
    for i in score:  # same light heading boost as production rerank
        head = set(tokenize(f"{chunks[i].title} {chunks[i].section}"))
        score[i] += 0.006 * len(qt & head) / max(len(qt), 1)
    return [chunks[i] for i in sorted(score, key=score.get, reverse=True)[:k]]


def chapter_of(sub: str) -> str:
    return sub.split(".")[0]


def run_mode(mode: str, qs) -> dict:
    idx = build(mode)
    chunks = idx[0]
    words = [len(c.text.split()) for c in chunks]
    rows = []
    for q in qs:
        groups = expected_for(q)
        top = search_mode(idx, q.question, 5)
        if mode == "default":
            hit_sub = all(any(c.subsection in g for c in top) for g in groups)
            hit_ch = all(any(chapter_of(c.subsection) in {chapter_of(s) for s in g} for c in top) for g in groups)
            top1_sub = any(top[0].subsection in g for g in groups)
            top1_ch = any(chapter_of(top[0].subsection) == chapter_of(s) for g in groups for s in g)
            top1_label = top[0].subsection
        else:
            def has(c, s):  # does the chapter chunk contain the subsection's text?
                return f"### {s} " in c.text
            hit_sub = all(any(has(c, s) for c in top for s in g) for g in groups)
            hit_ch = all(any(c.chunk_id.endswith("#" + chapter_of(g[0])) or
                             any(c.chunk_id.endswith("#" + chapter_of(s)) for s in g) for c in top) for g in groups)
            top1_sub = False  # a chapter chunk has no single subsection to cite
            top1_ch = any(top[0].chunk_id.endswith("#" + chapter_of(s)) for g in groups for s in g)
            top1_label = "ch " + top[0].chunk_id.split("#")[1]
        rows.append({"id": q.id, "expected": [g for g in groups], "hit5_chapter": hit_ch, "hit5_subsection": hit_sub,
                     "top1_chapter_correct": top1_ch, "top1_subsection_cited_correctly": top1_sub, "top1": top1_label})
    n = len(rows)
    return {"mode": "## chapters" if mode == "chapter" else "### subsections", "chunks": len(chunks),
            "avg_words": round(sum(words) / len(words)), "max_words": max(words), "n_questions": n,
            "hit5_chapter": sum(r["hit5_chapter"] for r in rows),
            "hit5_subsection_text": sum(r["hit5_subsection"] for r in rows),
            "top1_chapter": sum(r["top1_chapter_correct"] for r in rows),
            "top1_subsection_cited": sum(r["top1_subsection_cited_correctly"] for r in rows), "rows": rows}


def main() -> None:
    qs = [q for q in QUESTIONS if 15 <= q.id <= 35]
    t = time.time()
    out = [run_mode("chapter", qs), run_mode("default", qs)]
    print(f"{'setting':18}{'chunks':>7}{'avg w':>7}{'hit@5 ch':>10}{'hit@5 sub':>11}{'top1 ch':>9}{'top1 sub cited':>16}")
    for r in out:
        print(f"{r['mode']:18}{r['chunks']:>7}{r['avg_words']:>7}{r['hit5_chapter']:>7}/{r['n_questions']}"
              f"{r['hit5_subsection_text']:>8}/{r['n_questions']}{r['top1_chapter']:>6}/{r['n_questions']}"
              f"{r['top1_subsection_cited']:>13}/{r['n_questions']}")
    for qid in (31, 35):
        for r in out:
            row = next(x for x in r["rows"] if x["id"] == qid)
            print(f"Q{qid} {r['mode']}: top1={row['top1']} expected={row['expected']} hit5_sub={row['hit5_subsection']}")
    RESULTS.mkdir(exist_ok=True)
    p = RESULTS / f"chunking-{datetime.now():%Y%m%d-%H%M%S}.json"
    p.write_text(json.dumps({"date": datetime.now().isoformat(timespec="seconds"), "results": out}, indent=1))
    print(f"saved {p} ({time.time() - t:.0f}s)")


if __name__ == "__main__":
    main()
