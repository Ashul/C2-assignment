"""Append-only JSON-lines audit log. Never stores raw keys, retrieved text or raw query text.

The query is recorded only as a SHA-256 prefix and a length, so repeated queries can be
correlated without keeping anything a user may have pasted (such as a credential).
"""
import hashlib
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.config import get_settings

OUTCOMES = {"ok", "not_found", "refused", "unauthorized", "error"}
_lock = threading.Lock()


def log_event(team: str, key_id: str, tool: str, query: str, outcome: str,
              request_id: str | None = None) -> None:
    assert outcome in OUTCOMES, outcome
    rec = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "team": team,
        "key_id": key_id,
        "tool": tool,
        "query_sha256": hashlib.sha256((query or "").encode("utf-8")).hexdigest()[:16],
        "query_len": len(query or ""),
        "outcome": outcome,
        "request_id": request_id or uuid.uuid4().hex[:12],
    }
    path = Path(get_settings().log_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock, open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
        f.flush()
