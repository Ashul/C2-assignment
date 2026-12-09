from collections import Counter
from pathlib import Path

from app.ingest.chunker import chunk_all
from app.ingest.parser import load_documents

DATA = Path(__file__).resolve().parent.parent / "data" / "docs"


def test_parse_and_chunks():
    docs = load_documents(DATA)
    assert len(docs) == 12
    assert not any(p.name.startswith("test_questions") for p in DATA.glob("*"))
    chunks = chunk_all(docs)
    counts = Counter(c.doc_id + "@" + c.version for c in chunks)
    for k, v in sorted(counts.items()):
        print(k, v)
    assert counts["all-employee-handbook@4.0"] == 196
    assert len({c.chapter for c in chunks if c.doc_id == "all-employee-handbook"}) == 27
    assert counts["all-incident-runbook@2.0"] == 5
    for k in ("hr-leave-policy@1.0", "hr-leave-policy@2.0", "hr-salary-bands@3.1"):
        assert counts[k] == 4


def test_versions_and_ids():
    chunks = {c.chunk_id: c for c in chunk_all(load_documents(DATA))}
    assert "hr-leave-policy@1.0#annual-leave" in chunks
    assert "hr-leave-policy@2.0#annual-leave" in chunks
    assert all(c.superseded for c in chunks.values() if c.version == "1.0" and c.doc_id == "hr-leave-policy")
    assert not any(c.superseded for c in chunks.values() if c.doc_id == "hr-leave-policy" and c.version == "2.0")
    assert sum(c.superseded for c in chunks.values()) == 4
    h = chunks["all-employee-handbook@4.0#19.3"]
    assert h.subsection == "19.3" and h.chapter.startswith("19.")
    assert "24" in chunks["hr-leave-policy@2.0#annual-leave"].text
