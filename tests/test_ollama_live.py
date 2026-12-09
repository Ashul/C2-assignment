"""Tests that use the real local Ollama models. Run with: pytest -m ollama"""
import pytest

from tests.test_retrieval_filter import QUERIES
from app.retrieval.hybrid import search

pytestmark = pytest.mark.ollama


@pytest.fixture
def real_index(env):
    from app.ingest.indexer import build_index
    build_index(force=True)
    from tests.conftest import _reset_caches
    _reset_caches()


def test_leakage_with_real_embeddings(real_index):
    for q in QUERIES:
        assert all(h.team == "all" for h in search("general", q, k=10, threshold=False)), q
        assert not any(h.team == "hr" for h in search("finance", q, k=10, threshold=False)), q
    top = search("hr", "How many days of annual leave do employees get?", k=5)[0]
    assert top.chunk_id == "hr-leave-policy@2.0#annual-leave"
