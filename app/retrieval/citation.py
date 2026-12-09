"""Citations are built from chunk metadata only, never from model output."""


def citation_dict(doc_id: str, title: str, version: str, section: str, subsection: str, chapter: str = "") -> dict:
    if subsection:
        label = f"{title} - {chapter} - {section}"
    else:
        label = f"{title} - {section}"
    return {"doc_id": doc_id, "title": title, "version": version, "section": section,
            "subsection": subsection, "label": label}


def hit_citation(h) -> dict:
    return citation_dict(h.doc_id, h.title, h.version, h.section, h.subsection, h.chapter)
