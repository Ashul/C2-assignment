import hashlib
import math
import re
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DIM = 64


def stub_vec(text: str) -> list[float]:
    """Deterministic bag-of-words hash embedding (no Ollama needed)."""
    v = [0.0] * DIM
    for tok in re.findall(r"[a-z0-9]+", text.lower()):
        v[int(hashlib.md5(tok.encode()).hexdigest(), 16) % DIM] += 1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def _reset_caches():
    from app.config import get_settings
    from app.retrieval import bm25, store
    get_settings.cache_clear()
    store.reset_cache()
    bm25.reset_cache()


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Isolated settings: temp index, keystore and audit log; data docs from the repo."""
    monkeypatch.setenv("DATA_DIR", str(ROOT / "data" / "docs"))
    monkeypatch.setenv("INDEX_DIR", str(tmp_path / "index"))
    monkeypatch.setenv("KEYSTORE_PATH", str(tmp_path / "keystore.json"))
    monkeypatch.setenv("LOG_PATH", str(tmp_path / "logs" / "audit.jsonl"))
    monkeypatch.setenv("NOT_FOUND_MIN_MS", "0")
    for k in ("HR_KEY", "FINANCE_KEY", "GENERAL_KEY", "REVOKED_KEY"):
        monkeypatch.delenv(k, raising=False)
    _reset_caches()
    yield tmp_path
    _reset_caches()


@pytest.fixture
def stub_index(env, monkeypatch):
    from app import llm
    monkeypatch.setattr(llm, "embed_documents", lambda texts: [stub_vec(t) for t in texts])
    monkeypatch.setattr(llm, "embed_query", lambda q: stub_vec(q))
    from app.ingest.indexer import build_index
    build_index(force=True)
    _reset_caches()
    return env
