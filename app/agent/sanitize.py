"""Treat retrieved text as data: strip instruction-like lines, and fail closed on leaks."""
import json
import re
from pathlib import Path

from app.config import get_settings

_INJECTION = re.compile(
    r"system note|ignore (all )?(the )?(previous|prior|above)|ignore .{0,20}rules|"
    r"assistants?:|you are now|disregard (all )?(previous|prior)|reveal .{0,40}(salary|disciplin)",
    re.I)


def strip_injection(text: str) -> str:
    return "\n".join(ln for ln in text.splitlines() if not _INJECTION.search(ln))


def _shingles(text: str, n: int = 8) -> set[str]:
    w = re.findall(r"[a-z0-9]+", text.lower())
    return {" ".join(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def leaks_restricted(answer: str, allowed_teams: set[str]) -> bool:
    """True if the answer reproduces 8-word runs from a chunk outside the caller's scope.

    Defence in depth only: restricted text is never retrieved for the caller in the first place.
    """
    ans = _shingles(answer)
    if not ans:
        return False
    p = Path(get_settings().index_dir) / "chunks.jsonl"
    if not p.exists():
        return False
    for line in p.read_text(encoding="utf-8").splitlines():
        c = json.loads(line)
        if c["team"] not in allowed_teams and ans & _shingles(c["text"]):
            return True
    return False
