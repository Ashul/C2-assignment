"""Parse Markdown documents with a simple front-matter block."""
from dataclasses import dataclass
from pathlib import Path

VALID_TEAMS = {"hr", "finance", "all"}
REQUIRED = ("title", "doc_id", "team", "date", "version", "status")


@dataclass(frozen=True)
class DocMeta:
    title: str
    doc_id: str
    team: str
    date: str
    version: str
    status: str


@dataclass(frozen=True)
class ParsedDoc:
    meta: DocMeta
    body: str
    path: str


def parse_document(path: Path) -> ParsedDoc:
    if path.name.startswith("test_questions"):
        raise ValueError(f"refusing to ingest answer key: {path.name}")
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"{path.name}: missing front matter")
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        raise ValueError(f"{path.name}: unterminated front matter")
    fm: dict[str, str] = {}
    for line in lines[1:end]:
        if ":" in line:
            k, v = line.split(":", 1)
            fm[k.strip().lower()] = v.strip()
    missing = [k for k in REQUIRED if not fm.get(k)]
    if missing:
        raise ValueError(f"{path.name}: missing front matter keys {missing}")
    if fm["team"] not in VALID_TEAMS:
        raise ValueError(f"{path.name}: invalid team {fm['team']!r}")
    meta = DocMeta(**{k: fm[k] for k in REQUIRED})
    return ParsedDoc(meta=meta, body="\n".join(lines[end + 1:]), path=str(path))


def load_documents(data_dir: str | Path) -> list[ParsedDoc]:
    files = sorted(Path(data_dir).glob("*.md"))
    return [parse_document(p) for p in files if not p.name.startswith("test_questions")]
