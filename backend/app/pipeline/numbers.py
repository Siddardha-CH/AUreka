"""Exact number parsing for Indian financial documents. Always Decimal, never float."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

NIL_WORDS = {"nil", "not applicable", "na", "n.a.", "-", "–"}
_NUM = re.compile(r"^\(?-?[\d,]+(?:\.\d+)?\)?$")

MILLION_TO_CRORE = Decimal("10")      # 1 crore = 10 million
RUPEES_TO_CRORE = Decimal("10000000")  # 1 crore = 1,00,00,000


def parse_number(raw: str) -> Decimal | None:
    """'36,48,013' -> 3648013, '(177.37)' -> -177.37, 'Nil' -> 0. Returns None if not a number."""
    s = raw.strip().replace("₹", "").replace("Rs.", "").replace("Rs", "").strip()
    if s.lower() in NIL_WORDS:
        return Decimal(0)
    if not _NUM.match(s):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace(",", "")
    try:
        v = Decimal(s)
    except InvalidOperation:
        return None
    return -v if neg else v


def fmt(v: Decimal, places: int = 2) -> str:
    """Display formatting only; calculations keep the unrounded value."""
    q = Decimal(1).scaleb(-places)
    return str(v.quantize(q))
