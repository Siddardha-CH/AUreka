"""Document ingestion: turn each PDF into a page index with text, word boxes and metadata.

Nothing here calls an external service. Scanned pages are flagged for OCR (handled by ocr.py).
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import pymupdf

# Folder -> classification, following the package's own folder names.
CLASSIFICATION_BY_FOLDER = {
    "02_Public_Input_Data": "PUBLIC",
    "03_Redacted_Internal_Data": "RESTRICTED",
    "04 Expected Output": "CONFIDENTIAL",
    "01_Governance": "INTERNAL",
}

# (pattern on file name, doc_type, source_rank) — rank follows the package's source hierarchy.
DOC_TYPES = [
    (r"\bRHP\b|prospectus", "RHP", 1),
    (r"issue information|postanchor|post.?anchor", "EXCHANGE_FILING", 2),
    (r"anchor", "ANCHOR_FILING", 3),
    (r"investment|policy", "POLICY", 4),
    (r"capital market exposure", "CME", 4),
    (r"price band ad|rating rationale", "PUBLIC_SNAPSHOT", 5),
]

MIN_TEXT_CHARS = 50  # below this a page is treated as scanned


@dataclass
class Page:
    number: int          # 1-based, as printed in citations
    text: str
    scanned: bool
    width: float
    height: float
    ocr_conf: float | None = None   # set when the text came from OCR


@dataclass
class Document:
    doc_id: str
    name: str
    path: Path
    doc_type: str
    source_rank: int
    classification: str
    sha256: str
    ingested_at: str
    pages: list[Page] = field(default_factory=list)

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def scanned_pages(self) -> list[int]:
        return [p.number for p in self.pages if p.scanned]

    def meta(self) -> dict:
        return {
            "doc_id": self.doc_id, "name": self.name, "doc_type": self.doc_type,
            "source_rank": self.source_rank, "classification": self.classification,
            "pages": self.page_count, "ocr": bool(self.scanned_pages),
            "scanned_pages": self.scanned_pages, "sha256": self.sha256,
            "ingested_at": self.ingested_at, "version": "v1",
        }


def classify(path: Path) -> tuple[str, int, str]:
    name = path.stem.lower()
    doc_type, rank = "OTHER", 6
    for pattern, t, r in DOC_TYPES:
        if re.search(pattern, name, re.I):
            doc_type, rank = t, r
            break
    classification = next(
        (c for folder, c in CLASSIFICATION_BY_FOLDER.items() if folder in path.parts), "CONFIDENTIAL"
    )
    return doc_type, rank, classification


def doc_id_for(path: Path) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", path.stem.lower()).strip("_")
    return slug[:40]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ingest_pdf(path: Path) -> Document:
    doc_type, rank, classification = classify(path)
    doc = Document(
        doc_id=doc_id_for(path), name=path.name, path=path, doc_type=doc_type,
        source_rank=rank, classification=classification, sha256=sha256(path),
        ingested_at=datetime.now(timezone.utc).isoformat(),
    )
    with pymupdf.open(path) as pdf:
        for i, page in enumerate(pdf, start=1):
            text = page.get_text("text")
            doc.pages.append(Page(
                number=i, text=text, scanned=len(text.strip()) < MIN_TEXT_CHARS,
                width=page.rect.width, height=page.rect.height,
            ))
    return doc


def ingest_folder(root: Path, errors: list | None = None) -> dict[str, Document]:
    """Ingest every PDF under root. An unreadable file is skipped and reported, never fatal."""
    docs: dict[str, Document] = {}
    for path in sorted(root.rglob("*.pdf")):
        try:
            d = ingest_pdf(path)
        except Exception as e:  # corrupt, encrypted or truncated PDF
            if errors is not None:
                errors.append({"name": path.name, "error": f"{type(e).__name__}: {str(e)[:120]}"})
            continue
        if d.doc_id in docs:   # two files that slug to the same id: keep both, distinguishable
            d.doc_id = f"{d.doc_id}_{d.sha256[:6]}"
        docs[d.doc_id] = d
    return docs


def locate(doc: Document, page_number: int, snippet: str) -> list[float] | None:
    """Bounding box of a snippet on a page, for highlighting in the evidence viewer."""
    with pymupdf.open(doc.path) as pdf:
        hits = pdf[page_number - 1].search_for(snippet[:80])
    if not hits:
        return None
    r = hits[0]
    return [round(r.x0, 1), round(r.y0, 1), round(r.x1, 1), round(r.y1, 1)]
