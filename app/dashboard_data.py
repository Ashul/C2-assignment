"""Read-only data for the dashboard: team-scoped audit tail and aggregate eval results.
Both readers use whitelists, so raw questions, answers, key ids or unknown fields never leave.
"""
import json
from pathlib import Path
from app.config import get_settings

AUDIT_FIELDS = ("ts", "team", "tool", "outcome", "query_sha256", "query_len", "request_id")
TAIL_BYTES = 1_000_000


def recent_audit(team: str, limit: int = 25) -> list[dict]:
    path = Path(get_settings().log_path)
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - TAIL_BYTES))
            data = f.read()
            partial = size > TAIL_BYTES
    except OSError:
        return []
    lines = data.decode("utf-8", errors="replace").splitlines()
    if partial:
        lines = lines[1:]  # first line may be cut
    out = []
    for line in reversed(lines):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if not isinstance(row, dict) or row.get("team") != team or not isinstance(row.get("query_sha256"), str):
            continue
        out.append({k: row.get(k) for k in AUDIT_FIELDS})
        if len(out) >= limit:
            break
    return out


def _load(pattern: str, ok=lambda d: True):
    d = Path(get_settings().eval_results_dir)
    for f in sorted(d.glob(pattern), reverse=True):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
            if isinstance(data, dict) and ok(data):
                return data
        except (OSError, ValueError):
            continue
    return None


def _run(r: dict) -> dict:
    s, c = r["summary"], r.get("config") or {}
    extra = r.get("extra_key_refusals") or []
    qs = []
    for row in r.get("rows") or []:
        n = row.get("id")
        answerable = isinstance(n, int) and n <= 35
        qs.append({"id": n, "team": row.get("team"), "kind": "answerable" if answerable else "refusal",
                   "pass": bool(row.get("pass")), "hit5": row.get("hit5") if answerable else None})
    return {
        "date": c.get("date"), "chat_model": c.get("chat_model"), "embed_model": c.get("embed_model"),
        "answerable_pass": s.get("answerable_pass"), "answerable_total": s.get("answerable_total"),
        "answer_correct": s.get("answer_correct"), "citation_correct": s.get("citation_correct"),
        "hit5": s.get("hit5"), "refusal_pass": s.get("refusal_pass"), "refusal_total": s.get("refusal_total"),
        "extra_key_refusals_pass": sum(1 for e in extra if e.get("pass")),
        "extra_key_refusals_total": len(extra), "questions": qs}


CHUNK_FIELDS = ("mode", "chunks", "avg_words", "max_words", "n_questions", "hit5_chapter",
                "hit5_subsection_text", "top1_chapter", "top1_subsection_cited")


def latest_eval() -> dict:
    run = _load("run-*.json", lambda d: isinstance(d.get("summary"), dict))
    att = _load("attacks-*.json", lambda d: isinstance(d.get("results"), dict))
    chk = _load("chunking-*.json", lambda d: isinstance(d.get("results"), list))
    try:
        run = _run(run) if run else None
    except (AttributeError, TypeError):
        run = None
    if att:
        att = {"date": att.get("date"), "checks": [
            {"id": k, "pass": bool(v.get("pass"))} for k, v in sorted(att["results"].items())
            if isinstance(v, dict)]}
    if chk:
        chk = [{k: r.get(k) for k in CHUNK_FIELDS} for r in chk["results"] if isinstance(r, dict)]
    if not (run or att or chk):
        return {"available": False}
    return {"available": True, "run": run, "attacks": att, "chunking": chk}
