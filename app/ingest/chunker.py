"""Split documents into section chunks and mark superseded versions."""
import re
from dataclasses import asdict, dataclass

from packaging.version import InvalidVersion, Version

from app.ingest.parser import ParsedDoc

# doc_ids that are additionally split on '###' numbered subsections.
SUBSECTION_DOCS = {"all-employee-handbook"}

_H2 = re.compile(r"^##\s+(.+?)\s*$")
_H3 = re.compile(r"^###\s+(\d+\.\d+)\s+(.+?)\s*$")
_CHAPTER_NO = re.compile(r"^(\d+)\.")


@dataclass
class Chunk:
    chunk_id: str
    doc_id: str
    version: str
    title: str
    team: str
    date: str
    status: str
    superseded: bool
    section: str
    subsection: str
    chapter: str
    text: str

    def to_dict(self) -> dict:
        return asdict(self)


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def _ver(v: str) -> Version:
    try:
        return Version(v)
    except InvalidVersion:
        return Version("0")


def superseded_map(docs: list[ParsedDoc]) -> dict[tuple[str, str], bool]:
    """(doc_id, version) -> superseded. By status text or a higher version sharing doc_id."""
    latest: dict[str, Version] = {}
    for d in docs:
        v = _ver(d.meta.version)
        if d.meta.doc_id not in latest or v > latest[d.meta.doc_id]:
            latest[d.meta.doc_id] = v
    out = {}
    for d in docs:
        m = d.meta
        out[(m.doc_id, m.version)] = (
            m.status.lower().startswith("superseded") or _ver(m.version) < latest[m.doc_id]
        )
    return out


def _sections(body: str) -> list[tuple[str, list[str]]]:
    """Return [(h2 heading, lines)] ignoring anything before the first '##'."""
    out: list[tuple[str, list[str]]] = []
    for line in body.splitlines():
        m = _H2.match(line)
        if m and not line.startswith("###"):
            out.append((m.group(1), []))
        elif out:
            out[-1][1].append(line)
    return out


def chunk_document(doc: ParsedDoc, superseded: bool, mode: str = "default") -> list[Chunk]:
    """mode='default': '##' sections (handbook: '###' subsections).
    mode='chapter': whole '##' chapters for every doc (used by the chunking experiment)."""
    m = doc.meta
    chunks: list[Chunk] = []

    def make(slug, section, subsection, chapter, lines):
        text = "\n".join(lines).strip()
        if not text:
            return
        chunks.append(Chunk(
            chunk_id=f"{m.doc_id}@{m.version}#{slug}", doc_id=m.doc_id, version=m.version,
            title=m.title, team=m.team, date=m.date, status=m.status, superseded=superseded,
            section=section, subsection=subsection, chapter=chapter, text=text))

    split_sub = m.doc_id in SUBSECTION_DOCS and mode == "default"
    for heading, lines in _sections(doc.body):
        if not split_sub:
            cm = _CHAPTER_NO.match(heading)
            make(cm.group(1) if cm and m.doc_id in SUBSECTION_DOCS else slugify(heading),
                 heading, "", heading, lines)
            continue
        subs_list: list[tuple[str, str, list[str]]] = []
        for line in lines:
            hm = _H3.match(line)
            if hm:
                subs_list.append((hm.group(1), hm.group(2), []))
            elif subs_list:
                subs_list[-1][2].append(line)
        for num, name, sl in subs_list:
            make(num, f"{num} {name}", num, heading, sl)

    ids = [c.chunk_id for c in chunks]
    if len(ids) != len(set(ids)):
        dup = {i for i in ids if ids.count(i) > 1}
        raise ValueError(f"duplicate chunk ids in {m.doc_id}: {sorted(dup)}")
    return chunks


def chunk_all(docs: list[ParsedDoc], mode: str = "default") -> list[Chunk]:
    sup = superseded_map(docs)
    chunks: list[Chunk] = []
    for d in docs:
        chunks.extend(chunk_document(d, sup[(d.meta.doc_id, d.meta.version)], mode))
    ids = [c.chunk_id for c in chunks]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate chunk ids across corpus")
    return chunks
