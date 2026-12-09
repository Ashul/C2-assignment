"""Hashed API key store. Keys are never stored in plaintext."""
import hashlib
import hmac
import json
import os
from pathlib import Path

from app.config import get_settings


def hash_key(key: str) -> str:
    return hmac.new(get_settings().key_pepper.encode(), key.encode(), hashlib.sha256).hexdigest()


def _seed_records() -> list[dict]:
    s = get_settings()
    rows = [("hr", s.hr_key, "hr", False), ("finance", s.finance_key, "finance", False),
            ("general", s.general_key, "general", False), ("revoked", s.revoked_key, "general", True)]
    return [{"key_id": kid, "hash": hash_key(k), "team": team, "revoked": rev}
            for kid, k, team, rev in rows]


def seed_keystore(force: bool = False) -> int:
    path = Path(get_settings().keystore_path)
    if path.exists() and not force:
        return len(load_keystore())
    path.parent.mkdir(parents=True, exist_ok=True)
    recs = _seed_records()
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(recs, indent=2))
    os.chmod(tmp, 0o600)
    tmp.replace(path)
    return len(recs)


def load_keystore() -> list[dict]:
    path = Path(get_settings().keystore_path)
    if not path.exists():
        seed_keystore()
    return json.loads(path.read_text())


def revoke(key_id: str) -> bool:
    recs = load_keystore()
    hit = False
    for r in recs:
        if r["key_id"] == key_id:
            r["revoked"], hit = True, True
    Path(get_settings().keystore_path).write_text(json.dumps(recs, indent=2))
    return hit
