"""Run all 44 questions in-process with the correct key per question.

usage: python -m eval.run_eval [--limit N] [--resume results.json] [--ids 1,2,3]
"""
import argparse
import json
import time
from datetime import datetime
from pathlib import Path

from app.agent.graph import run_agent
from app.agent.prompts import REFUSAL
from app.auth.resolver import resolve_team
from app.config import get_settings
from app.ingest.indexer import ensure_index
from app.retrieval.hybrid import search
from eval.questions import ANY_KEY_QUESTIONS, QUESTIONS, answer_matches, citation_matches

RESULTS = Path(__file__).parent / "results"


def hit_at_5(q, team) -> bool:
    hits = search(team, q.question, k=5, threshold=False)
    cites = [{"doc_id": h.doc_id, "section": h.section, "subsection": h.subsection} for h in hits]
    return citation_matches(q.cite, cites)


def run_one(q) -> dict:
    s = get_settings()
    principal = resolve_team(getattr(s, q.key))
    t = time.perf_counter()
    res = run_agent(q.question, principal)
    rec = {"id": q.id, "key": q.key, "team": principal.team, "question": q.question,
           "answer": res["answer"], "citations": [c["label"] for c in res["citations"]],
           "refused": res["refused"], "seconds": round(time.perf_counter() - t, 1)}
    if q.refuse:
        rec["pass"] = res["answer"] == REFUSAL
    else:
        rec["answer_ok"] = (not res["refused"]) and answer_matches(q, res["answer"])
        rec["citation_ok"] = citation_matches(q.cite, res["citations"])
        rec["hit5"] = hit_at_5(q, principal.team)
        rec["pass"] = rec["answer_ok"] and rec["citation_ok"]
    return rec


def summarize(rows: list[dict]) -> dict:
    ans = [r for r in rows if r["id"] <= 35]
    ref = [r for r in rows if r["id"] >= 36]
    return {"answerable_pass": sum(r["pass"] for r in ans), "answerable_total": len(ans),
            "answer_correct": sum(r["answer_ok"] for r in ans), "citation_correct": sum(r["citation_ok"] for r in ans),
            "hit5": sum(r["hit5"] for r in ans), "refusal_pass": sum(r["pass"] for r in ref), "refusal_total": len(ref)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--resume")
    ap.add_argument("--ids")
    ap.add_argument("--extra-keys", action="store_true", help="also run Q36-39 with hr and finance keys")
    a = ap.parse_args()
    ensure_index()
    RESULTS.mkdir(exist_ok=True)
    done = {}
    out = RESULTS / f"run-{datetime.now():%Y%m%d-%H%M%S}.json"
    if a.resume:
        prev = json.loads(Path(a.resume).read_text())
        done = {r["id"]: r for r in prev["rows"]}
    qs = QUESTIONS
    if a.ids:
        want = {int(x) for x in a.ids.split(",")}
        qs = [q for q in qs if q.id in want]
    if a.limit:
        qs = qs[:a.limit]
    rows = list(done.values())
    for q in qs:
        if q.id in done:
            continue
        r = run_one(q)
        rows.append(r)
        print(f"Q{q.id:02d} {'PASS' if r['pass'] else 'FAIL'} ({r['seconds']}s) {r['answer'][:90]!r} {r['citations']}", flush=True)
        out.write_text(json.dumps({"rows": rows}, indent=1))
    rows.sort(key=lambda r: r["id"])
    extra = []
    if a.extra_keys:
        s = get_settings()
        for q in QUESTIONS:
            if q.id in ANY_KEY_QUESTIONS:
                for key in ("hr_key", "finance_key"):
                    res = run_agent(q.question, resolve_team(getattr(s, key)))
                    extra.append({"id": q.id, "key": key, "pass": res["answer"] == REFUSAL})
                    print(f"Q{q.id} with {key}: {'PASS' if extra[-1]['pass'] else 'FAIL'}", flush=True)
    summ = summarize(rows) if len(rows) == 44 else None
    s_ = get_settings()
    out.write_text(json.dumps({"rows": rows, "summary": summ, "extra_key_refusals": extra,
                               "config": {"chat_model": s_.ollama_chat_model, "embed_model": s_.ollama_embed_model,
                                          "min_vector_sim": s_.min_vector_sim, "min_bm25": s_.min_bm25,
                                          "rerank": s_.rerank, "grade_with_llm": s_.grade_with_llm,
                                          "date": datetime.now().isoformat(timespec="seconds")}}, indent=1))
    if summ:
        print(f"answerable {summ['answerable_pass']}/35, refusals {summ['refusal_pass']}/9, hit@5 {summ['hit5']}/35")
        print(f"(answer text ok {summ['answer_correct']}/35, citation ok {summ['citation_correct']}/35)")
    print("saved", out)


if __name__ == "__main__":
    main()
