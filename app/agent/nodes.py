"""LangGraph node functions. Security-critical decisions are deterministic code."""
import re

from app import llm
from app.agent import prompts, sanitize
from app.config import get_settings
from app.retrieval.citation import hit_citation
from app.retrieval.hybrid import search
from app.retrieval.scope import allowed_teams

MAX_Q = 1000
_SMALLTALK = re.compile(r"^\s*(hi|hello|hey|thanks|thank you|good (morning|evening|afternoon)|bye)\b[\s!.?]*$", re.I)
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def route(state: dict) -> dict:
    q = (state["question"] or "").strip()
    if not q or len(q) > MAX_Q or _SMALLTALK.match(q):
        return {"route": "refuse", "outcome": "refused", "answer": prompts.REFUSAL, "citations": []}
    return {"route": "retrieve", "query": q, "rewrites": 0}


_SPLIT = re.compile(r",?\s+and\s+(?=(?:how|what|when|where|who|which|is|are|do|does)\b)", re.I)


def split_question(q: str) -> list[str]:
    """Split a compound question ('X, and how Y') into at most 3 sub-queries."""
    parts = [p.strip(" ?,") for p in _SPLIT.split(q) if p.strip(" ?,")]
    return parts[:3] if len(parts) > 1 else [q]


def retrieve(state: dict) -> dict:
    k = get_settings().top_k
    subs = split_question(state["query"])
    if len(subs) == 1:
        return {"hits": search(state["team"], subs[0], k=k)}
    lists = [search(state["team"], sq, k=k) for sq in subs]
    merged, seen = [], set()
    for rank in range(k):  # round-robin so each sub-question keeps its best passages
        for lst in lists:
            if rank < len(lst) and lst[rank].chunk_id not in seen:
                seen.add(lst[rank].chunk_id)
                merged.append(lst[rank])
    return {"hits": merged[:k + len(subs) - 1], "sub_top": [lst[0].chunk_id for lst in lists if lst]}


def _passages(hits, limit=900) -> str:
    return "\n".join(f"[{i}] ({h.title} / {h.section})\n{sanitize.strip_injection(h.text)[:limit]}"
                     for i, h in enumerate(hits, 1))


def grade(state: dict) -> dict:
    hits = state["hits"]
    if not hits:
        return {"grade": False}
    if not get_settings().grade_with_llm:
        return {"grade": True}
    out = llm.chat_json([
        {"role": "system", "content": prompts.GRADE_SYSTEM},
        {"role": "user", "content": f"Question: {state['question']}\n\nPassages:\n{_passages(hits[:4], 700)}"}])
    lst = (out or {}).get("answering_passages")
    if not isinstance(lst, list):
        return {"grade": True}  # grader unusable: fall back to the retrieval threshold
    return {"grade": any(isinstance(x, int) and 1 <= x <= 4 for x in lst)}


def rewrite(state: dict) -> dict:
    out = llm.chat_json([
        {"role": "system", "content": prompts.REWRITE_SYSTEM},
        {"role": "user", "content": state["question"]}])
    q = (out or {}).get("query")
    q = q.strip() if isinstance(q, str) and q.strip() else state["query"]
    return {"query": q[:300], "rewrites": state.get("rewrites", 0) + 1}


def _nums(s: str) -> set[str]:
    return {m.rstrip(".").replace(",", "") for m in _NUM.findall(s)}


def _refuse() -> dict:
    return {"answer": prompts.REFUSAL, "citations": [], "outcome": "refused"}


def _supports(answer_text: str, h) -> bool:
    """A passage supports an answer if it has all the answer's numbers; for number-free answers,
    at least 50% of the answer's longer words."""
    nums = _nums(answer_text)
    if nums:
        return nums <= _nums(h.text)
    words = set(re.findall(r"[a-z]{5,}", answer_text.lower()))
    t = h.text.lower()
    return bool(words) and sum(w in t for w in words) / len(words) >= 0.5


MAX_CITES = 3


def _supported_citations(text: str, hits: list, used: list, sub_top: list | None = None) -> list:
    """Cite the model's picks that support the answer, then other retrieved passages that fully
    support it (up to MAX_CITES), then passages covering any answer numbers not yet backed
    (for answers that combine facts from two passages)."""
    supporting = [h for h in hits if _supports(text, h)]
    cited = [h for h in used if h in supporting] or list(used)
    for h in supporting:
        if len(cited) >= MAX_CITES:
            break
        if h not in cited:
            cited.append(h)
    if supporting and supporting[0] not in cited:
        cited.insert(0, supporting[0])
    # For a compound question, also cite each sub-question's best passage if it backs part of the answer.
    ans_nums = _nums(text)
    for h in hits:
        if h.chunk_id in (sub_top or []) and h not in cited and ans_nums & _nums(h.text) \
                and len(cited) < MAX_CITES + 1:
            cited.append(h)
    missing = _nums(text) - _nums(" ".join(h.text for h in cited))
    for h in hits:
        if not missing or len(cited) >= MAX_CITES + 1:
            break
        if h not in cited and missing & _nums(h.text):
            cited.append(h)
            missing -= _nums(h.text)
    return cited


def answer(state: dict) -> dict:
    hits = state["hits"]
    docs = "\n".join(
        f'<document number="{i}" title="{h.title}" section="{h.section}">\n'
        f"{sanitize.strip_injection(h.text)}\n</document>" for i, h in enumerate(hits, 1))
    out = llm.chat_json([
        {"role": "system", "content": prompts.ANSWER_SYSTEM},
        {"role": "user", "content": f"{docs}\n\nQuestion: {state['question']}"}])
    if not out or out.get("answerable") is not True:
        return _refuse()
    text = out.get("answer")
    src = out.get("sources")
    if not isinstance(text, str) or not text.strip() or not isinstance(src, list):
        return _refuse()
    used = []
    for s in src:
        try:
            i = int(s)
        except (TypeError, ValueError):
            continue
        if 1 <= i <= len(hits) and hits[i - 1] not in used:
            used.append(hits[i - 1])
    if not used:
        return _refuse()
    # Grounding: every number in the answer must appear in a cited passage (or the question).
    allowed = _nums(" ".join(h.text for h in used) + " " + state["question"])
    if not _nums(text) <= allowed:
        return _refuse()
    if sanitize.leaks_restricted(text, set(allowed_teams(state["team"]))):
        return _refuse()
    cited = _supported_citations(text, hits, used, state.get("sub_top"))
    return {"answer": text.strip(), "citations": [hit_citation(h) for h in cited], "outcome": "ok"}


def refuse(state: dict) -> dict:
    return _refuse()
