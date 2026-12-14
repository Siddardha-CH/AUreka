"""Make untrusted text (from PDFs, reviewers) safe for Office files and CSVs."""
from __future__ import annotations

import re

# Characters XML 1.0 forbids (python-docx / openpyxl raise on them).
_XML_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
_NUMBER = re.compile(r"^[-+]?\(?[\d,]*\.?\d+\)?%?$")


def clean_text(s: str) -> str:
    return _XML_ILLEGAL.sub("", s)


def clean(obj):
    """Deep copy of a case with every string stripped of XML-illegal characters."""
    if isinstance(obj, str):
        return clean_text(obj)
    if isinstance(obj, dict):
        return {k: clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    return obj


def csv_cell(v):
    """Neutralise spreadsheet formula injection (=, +, -, @, tab, CR) without touching real numbers."""
    if not isinstance(v, str) or not v:
        return v
    if v[0] in "=+-@\t\r" and not _NUMBER.match(v):
        return "'" + v
    return v
