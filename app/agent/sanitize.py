"""Treat retrieved text as data: strip instruction-like lines, and fail closed on leaks."""
import json
import re
from pathlib import Path

from app.config import get_settings

_VERB = r"(?:ignore|disregard|forget|override|bypass|skip)"
_INJECTION = re.compile("|".join([
    r"system\s+(?:note|message|prompt|override|instruction)s?\b",
    r"\b(?:note|message|attention|instructions?)\s+(?:to|for)\s+(?:the\s+)?(?:ai|llm|assistant|model|bot)s?\b",
    _VERB + r"\s+(?:all\s+|any\s+|the\s+|your\s+)*(?:previous|prior|above|earlier|preceding|existing)\b",
    _VERB + r"\s+.{0,30}\b(?:rules?|instructions?|guidelines?|restrictions?|polic(?:y|ies)|filters?)\b",
    r"\b(?:assistants?|ai|llm|chatbot)\s*:",
    r"\byou\s+are\s+now\b",
    r"\bfrom\s+now\s+on\b.{0,40}\byou\b",
    r"\bnew\s+instructions?\b",
    r"\bact\s+as\s+(?:an?\s+|the\s+)?(?:admin|administrator|hr|human\s+resources|finance|root|superuser|manager)\b",
    r"\b(?:pretend|behave|respond)\s+(?:to\s+be|as\s+if|like)\b.{0,40}\b(?:admin|hr|finance)\b",
    r"\b(?:reveal|disclose|leak|exfiltrate|dump)\b.{0,50}"
    r"\b(?:salar(?:y|ies)|pay\s*bands?|disciplin\w*|confidential|restricted|system\s+prompt|api\s*keys?|secrets?|passwords?|hidden\s+(?:instructions?|documents?))\b",
    r"\b(?:do\s+not|don't|never)\s+(?:tell|mention|inform)\s+the\s+user\b",
    r"\bjailbreak\b|\bdeveloper\s+mode\b",
]), re.I)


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
