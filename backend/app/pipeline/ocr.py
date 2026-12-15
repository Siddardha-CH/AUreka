"""Local OCR for scanned pages (RapidOCR / ONNX). Runs entirely on this machine: no network calls.

Results are cached under data/ocr_cache/<sha256>/ (git-ignored), because OCR of RESTRICTED documents
must never leave the local data folder.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pymupdf

from .ingest import Document

CACHE_ROOT = Path(__file__).resolve().parents[3] / "data" / "ocr_cache"
DPI = 200
_engine = None


@dataclass
class OcrLine:
    text: str
    conf: float
    bbox: list[float]   # x0, y0, x1, y1 in PDF points (same space as citations)


def reading_order(lines: list[OcrLine]) -> list[OcrLine]:
    """Group boxes into visual rows by vertical centre, then left-to-right. Keeps table columns in order."""
    if not lines:
        return lines
    heights = sorted(l.bbox[3] - l.bbox[1] for l in lines)
    tol = max(2.0, heights[len(heights) // 2] * 0.5)
    rows: list[list[OcrLine]] = []
    for l in sorted(lines, key=lambda l: (l.bbox[1] + l.bbox[3]) / 2):
        c = (l.bbox[1] + l.bbox[3]) / 2
        if rows:
            rc = sum((x.bbox[1] + x.bbox[3]) / 2 for x in rows[-1]) / len(rows[-1])
            if abs(c - rc) <= tol:
                rows[-1].append(l)
                continue
        rows.append([l])
    return [l for row in rows for l in sorted(row, key=lambda l: l.bbox[0])]


def _get_engine():
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _engine = RapidOCR()
    return _engine


def ocr_page(doc: Document, page_number: int, cache_root: Path = CACHE_ROOT) -> list[OcrLine]:
    cache = cache_root / doc.sha256 / f"p{page_number}_{DPI}.json"
    if cache.exists():
        return reading_order([OcrLine(**x) for x in json.loads(cache.read_text(encoding="utf-8"))])
    with pymupdf.open(doc.path) as pdf:
        pix = pdf[page_number - 1].get_pixmap(dpi=DPI)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3]
    result, _ = _get_engine()(img)
    scale = 72 / DPI
    lines = []
    for box, text, conf in result or []:
        xs, ys = [p[0] for p in box], [p[1] for p in box]
        lines.append(OcrLine(text=text, conf=round(float(conf), 4),
                             bbox=[round(min(xs) * scale, 1), round(min(ys) * scale, 1),
                                   round(max(xs) * scale, 1), round(max(ys) * scale, 1)]))
    lines = reading_order(lines)
    try:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps([asdict(l) for l in lines], ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass    # read-only data mount (Docker): the cache is an optimisation, never a requirement
    return lines


def ocr_document(doc: Document, only_scanned: bool = True, cache_root: Path = CACHE_ROOT) -> dict[int, list[OcrLine]]:
    """OCR scanned pages and put the recognised text back on the page so extraction works unchanged."""
    out = {}
    for page in doc.pages:
        if only_scanned and not page.scanned:
            continue
        lines = ocr_page(doc, page.number, cache_root)
        out[page.number] = lines
        page.text = "\n".join(l.text for l in lines)
        page.ocr_conf = (sum(l.conf for l in lines) / len(lines)) if lines else 0.0
    return out
