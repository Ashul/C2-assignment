"""Build the Chroma collection and the chunks.jsonl file used by BM25."""
import hashlib
import json
import shutil
from pathlib import Path

import chromadb

from app import llm
from app.config import get_settings
from app.ingest.chunker import Chunk, chunk_all
from app.ingest.parser import load_documents

COLLECTION = "ska_chunks"


def index_text(c: Chunk) -> str:
    """Text that gets embedded and BM25-indexed: title and section make headings searchable."""
    return f"{c.title} - {c.section}\n{c.text}"


def get_client(index_dir: str):
    return chromadb.PersistentClient(
        path=str(Path(index_dir) / "chroma"),
        settings=chromadb.Settings(anonymized_telemetry=False),
    )


def corpus_hash(data_dir: str) -> str:
    h = hashlib.sha256()
    for p in sorted(Path(data_dir).glob("*.md")):
        if p.name.startswith("test_questions"):
            continue
        h.update(p.name.encode())
        h.update(p.read_bytes())
    h.update(get_settings().ollama_embed_model.encode())
    return h.hexdigest()


def chroma_metadata(c: Chunk) -> dict:
    return {"team": c.team, "superseded": c.superseded, "doc_id": c.doc_id, "version": c.version,
            "subsection": c.subsection, "section": c.section, "title": c.title,
            "chapter": c.chapter, "date": c.date}


def index_is_current() -> bool:
    s = get_settings()
    marker = Path(s.index_dir) / "index.ok"
    return marker.exists() and marker.read_text().strip() == corpus_hash(s.data_dir)


def build_index(force: bool = False, dry_run: bool = False) -> list[Chunk]:
    s = get_settings()
    docs = load_documents(s.data_dir)
    chunks = chunk_all(docs)
    if dry_run:
        return chunks
    if not force and index_is_current():
        return chunks
    idx = Path(s.index_dir)
    if idx.exists():
        shutil.rmtree(idx)
    idx.mkdir(parents=True)
    client = get_client(s.index_dir)
    col = client.create_collection(COLLECTION, metadata={"hnsw:space": "cosine"})
    for i in range(0, len(chunks), 64):
        part = chunks[i:i + 64]
        col.add(ids=[c.chunk_id for c in part],
                embeddings=llm.embed_documents([index_text(c) for c in part]),
                documents=[c.text for c in part],
                metadatas=[chroma_metadata(c) for c in part])
    with open(idx / "chunks.jsonl", "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c.to_dict()) + "\n")
    (idx / "index.ok").write_text(corpus_hash(s.data_dir))
    return chunks


def ensure_index() -> None:
    if not index_is_current():
        build_index()
