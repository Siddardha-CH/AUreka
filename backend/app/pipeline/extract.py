"""Cited field extraction.

Each FieldSpec lists where a field may be found (document type + regex). Every match becomes a
Candidate carrying the exact snippet and page. The winner is the candidate from the highest-ranked
source; if candidates disagree, a SOURCE_CONFLICT exception is raised instead of silently choosing.
Deterministic: no AI is involved in pulling numbers.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Callable

from .ingest import Document, locate
from .numbers import MILLION_TO_CRORE, parse_number


def norm(text: str) -> str:
    return " ".join(text.split())


@dataclass
class Candidate:
    value: Decimal | str
    raw: str
    doc_id: str
    doc_type: str
    rank: int
    page: int
    snippet: str


@dataclass
class Source:
    doc_type: str
    pattern: str
    group: int = 1
    convert: Callable[[str], Decimal | str | None] | None = None
    pages: tuple[int, int] | None = None   # optional 1-based inclusive page window
    ocr_pattern: str | None = None           # tolerant variant used only on OCR'd pages


@dataclass
class FieldSpec:
    field_id: str
    label: str
    section: str
    unit: str
    sources: list[Source]
    period: str | None = None
    critical: bool = True
    # Field-level authority overriding the general hierarchy, e.g. the anchor filing is the
    # primary source for anchor data (data document, source hierarchy table).
    prefer: tuple[str, ...] = ()


@dataclass
class FieldResult:
    spec: FieldSpec
    value: Decimal | str | None
    chosen: Candidate | None
    candidates: list[Candidate] = field(default_factory=list)
    conflict: bool = False

    def confidence(self) -> float:
        if self.chosen is None:
            return 0.0
        agreeing = sum(1 for c in self.candidates if same_value(c.value, self.chosen.value))
        base = 0.9 if self.chosen.rank <= 2 else 0.8
        if self.conflict:
            return 0.5
        return min(0.99, base + 0.04 * (agreeing - 1))


def as_int(s: str) -> Decimal | None:
    return parse_number(s)


def as_text(s: str) -> str:
    return norm(s).strip(" .,:;")


def million_to_crore(s: str) -> Decimal | None:
    v = parse_number(s)
    return None if v is None else v / MILLION_TO_CRORE


def loosen(label_regex: str) -> str:
    """OCR drops spaces in bold text and the ₹ glyph: make both optional in a LABEL pattern (never numbers)."""
    s = label_regex.replace(r"\s+", " ").replace("₹", "₹?")
    return re.sub(r" +", r"\\s*", s)


def _search(doc: Document, src: Source) -> Candidate | None:
    rx = re.compile(src.pattern, re.I | re.S)
    rx_ocr = re.compile(src.ocr_pattern, re.I | re.S) if src.ocr_pattern else None
    lo, hi = src.pages or (1, doc.page_count)
    for page in doc.pages[lo - 1: hi]:
        text = norm(page.text)
        use = rx_ocr if (rx_ocr is not None and page.ocr_conf is not None) else rx
        m = use.search(text)
        if not m:
            continue
        raw = m.group(src.group)
        value = (src.convert or as_text)(raw)
        if value is None:
            continue
        return Candidate(value=value, raw=raw, doc_id=doc.doc_id, doc_type=doc.doc_type,
                         rank=doc.source_rank, page=page.number,
                         # centre the quote on the value itself (a table title can be far above the row)
                         snippet=text[max(m.start(src.group) - 140, m.start(0)): m.end(src.group) + 60].strip())
    return None


def same_value(a, b) -> bool:
    """Numbers compare exactly; text compares ignoring case, spacing and punctuation."""
    if isinstance(a, Decimal) and isinstance(b, Decimal):
        return a == b
    key = lambda x: re.sub(r"[^a-z0-9]", "", str(x).casefold())
    return key(a) == key(b)


def extract_field(spec: FieldSpec, docs: dict[str, Document]) -> FieldResult:
    cands: list[Candidate] = []
    for src in spec.sources:
        for doc in docs.values():
            if doc.doc_type != src.doc_type:
                continue
            c = _search(doc, src)
            if c and not any(x.doc_id == c.doc_id for x in cands):
                cands.append(c)
    if not cands:
        return FieldResult(spec, None, None, [])
    pref = {t: i for i, t in enumerate(spec.prefer)}
    cands.sort(key=lambda c: (pref.get(c.doc_type, len(pref)), c.rank))
    chosen = cands[0]
    conflict = any(not same_value(c.value, chosen.value) for c in cands[1:])
    return FieldResult(spec, chosen.value, chosen, cands, conflict)


# ---------------------------------------------------------------- financial table rows
PERIODS = ["Q1 FY27 (Jun-26)", "FY26", "FY25", "FY24"]
_N = r"(\(?-?[\d,]+\.\d+\)?|-)"
ROW4 = r"\s+".join([_N] * 4)


def row_specs(fid: str, label: str, row_regex: str, title_regex: str, unit: str = "INR_CR",
              convert=million_to_crore, critical=True) -> list[FieldSpec]:
    """One FieldSpec per period, all reading the same table row (4 period columns)."""
    specs = []
    for i, period in enumerate(PERIODS):
        pat = title_regex + r".*?" + row_regex + r"\s+" + ROW4
        ocr_pat = loosen(title_regex) + r".*?" + loosen(row_regex) + r"\s+" + ROW4
        specs.append(FieldSpec(
            field_id=f"{fid}_{period.split()[0].lower()}", label=f"{label} {period}",
            section="Financials", unit=unit, period=period, critical=critical and i == 1,
            sources=[Source("RHP", pat, group=i + 1, convert=convert, ocr_pattern=ocr_pat)],
        ))
    return specs


PL = r"Summary of restated consolidated statement of profit and loss \(in ₹ million"
BS = r"Summary of restated consolidated (?:statement of )?assets and liabilities"

ISSUE_FIELDS: list[FieldSpec] = [
    FieldSpec("issuer_name", "Issuer name", "Issuer", "TEXT", [
        Source("RHP", r"Book Built Offer\s+(.+?LIMITED)\s+CORPORATE IDENTITY", pages=(1, 1)),
        Source("EXCHANGE_FILING", r"Company Name\s+(.+?Limited)\s+Issue size"),
    ]),
    FieldSpec("cin", "Corporate Identity Number", "Issuer", "TEXT", [
        Source("RHP", r"CORPORATE IDENTITY NUMBER:\s*([A-Z0-9]{21})", pages=(1, 1)),
        Source("ANCHOR_FILING", r"CIN:\s*([A-Z0-9]{21})"),
    ], critical=False),
    FieldSpec("symbol", "NSE symbol", "Issuer", "TEXT", [
        Source("EXCHANGE_FILING", r"(?:Security symbol|Symbol)\s+([A-Z]{3,})\b"),
    ], critical=False),
    FieldSpec("promoters", "Promoters", "Issuer", "TEXT", [
        Source("RHP", r"OUR PROMOTERS:\s*(.+?)\s+DETAILS OF THE OFFER", pages=(1, 1)),
    ]),
    FieldSpec("face_value", "Face value per share", "Offer", "INR", [
        Source("EXCHANGE_FILING", r"Face Value\s+Rs\.\s*([\d.]+)\s+per Equity Share", convert=as_int),
        Source("RHP", r"face value of the Equity Shares is ₹\s*([\d.]+)", convert=as_int),
    ]),
    FieldSpec("price_band_lower", "Price band (lower)", "Offer", "INR", [
        Source("EXCHANGE_FILING", r"Price Range\s+Rs\.\s*([\d,]+)\s+to\s+Rs\.\s*([\d,]+)", 1, as_int),
    ]),
    FieldSpec("price_band_upper", "Price band (upper)", "Offer", "INR", [
        Source("EXCHANGE_FILING", r"Price Range\s+Rs\.\s*([\d,]+)\s+to\s+Rs\.\s*([\d,]+)", 2, as_int),
        Source("ANCHOR_FILING", r"Anchor Investor Allocation Price of ₹\s*([\d,]+)(?:\.00)?", 1, as_int),
    ]),
    FieldSpec("lot_size", "Bid lot (shares)", "Offer", "COUNT", [
        Source("EXCHANGE_FILING", r"(?:Bid Lot|Lot size)\s+(\d+)\s+Equity shares", convert=as_int),
    ]),
    FieldSpec("fresh_issue_shares", "Fresh issue (shares)", "Offer", "COUNT", [
        Source("RHP", r"Offer for\s+Sale\s+(Not\s+applicable)", convert=as_int, pages=(1, 1)),
    ]),
    FieldSpec("ofs_shares", "Offer for sale (shares)", "Offer", "COUNT", [
        Source("RHP", r"Up to ([\d,]+) Equity Shares of face value of ₹2 each aggregating", convert=as_int, pages=(1, 1)),
        Source("EXCHANGE_FILING", r"Offer for Sale of up to ([\d,]+)\s+Equity Shares", convert=as_int),
    ]),
    FieldSpec("employee_reservation_shares", "Employee reservation (shares)", "Offer", "COUNT", [
        Source("EXCHANGE_FILING", r"Employee Reservation Portion of up to\s+([\d,]+)", convert=as_int),
    ], critical=False),
    FieldSpec("employee_discount", "Employee discount per share", "Offer", "INR", [
        Source("EXCHANGE_FILING", r"Discount\s+Rs\.\s*([\d,]+)\s+per equity share", convert=as_int),
    ], critical=False),
    FieldSpec("anchor_shares", "Anchor allocation (shares)", "Anchor", "COUNT", [
        Source("ANCHOR_FILING", r"allocation of\s+([\d,]+)\s+Equity Shares in aggregate", convert=as_int),
        Source("EXCHANGE_FILING", r"Anchor\s+reservation portion of\s+([\d,]+)", convert=as_int),
    ], prefer=("ANCHOR_FILING",)),
    FieldSpec("issue_open", "Issue open date", "Offer", "DATE", [
        Source("EXCHANGE_FILING", r"Issue Period\s+(\d{2}-\w{3}-\d{4})\s+to\s+(\d{2}-\w{3}-\d{4})", 1),
    ]),
    FieldSpec("issue_close", "Issue close date", "Offer", "DATE", [
        Source("EXCHANGE_FILING", r"Issue Period\s+(\d{2}-\w{3}-\d{4})\s+to\s+(\d{2}-\w{3}-\d{4})", 2),
    ]),
    FieldSpec("brlms", "Book running lead managers", "Offer", "TEXT", [
        Source("EXCHANGE_FILING", r"Book Running Lead Managers?\s+(.+?)\s+Sponsor Bank"),
    ]),
    FieldSpec("registrar", "Registrar", "Offer", "TEXT", [
        Source("EXCHANGE_FILING", r"(?:Registrar to Issue|Name of the Registrar)\s+(.+?Limited)"),
    ], critical=False),
    FieldSpec("pre_issue_shares", "Pre-issue equity shares", "Capital", "COUNT", [
        Source("RHP", r"PAID-UP SHARE CAPITAL BEFORE THE OFFER\s+1\.\s+([\d,]+)\s+Equity Shares", convert=as_int),
    ]),
    FieldSpec("post_issue_shares", "Post-issue equity shares", "Capital", "COUNT", [
        Source("RHP", r"PAID-UP SHARE CAPITAL AFTER THE OFFER\*?\s+1\.\s+([\d,]+)\s+Equity Shares", convert=as_int),
        Source("RHP", r"outstanding prior to and after the Offer.{0,80}?([\d,]{9,})\s+Equity Shares", convert=as_int),
    ]),
    FieldSpec("credit_rating", "Long-term credit rating", "Credit", "TEXT", [
        Source("PUBLIC_SNAPSHOT", r"Long Term Rating\s+(Crisil [A-D][A-Z]*[+-]?\s*/\s*\w+)"),
    ]),
]

FINANCIAL_FIELDS: list[FieldSpec] = [
    *row_specs("revenue", "Revenue from operations", r"Revenue from Operations", PL),
    *row_specs("other_income", "Other income", r"Other Income", PL, critical=False),
    *row_specs("total_income", "Total income", r"Total Income", PL, critical=False),
    *row_specs("finance_costs", "Finance costs", r"Finance Costs", PL, critical=False),
    *row_specs("dep_amort", "Depreciation and amortisation", r"Depreciation and Amortisation Expenses", PL, critical=False),
    *row_specs("pbt_pre_exceptional", "Profit before exceptional items and tax",
               r"Profit / \(Loss\) before exceptional and extraordinary items and tax", PL, critical=False),
    *row_specs("pat", "PAT (restated profit for the year)", r"Restated Profit for the year, net of Tax", PL),
    *row_specs("diluted_eps", "Diluted EPS", r"Diluted earnings per share \(face value of ₹ 2 each\) \(in ₹\)", PL,
               unit="INR", convert=parse_number),
    *row_specs("total_equity", "Total equity (net worth)", r"Total Equity", BS),
]

ALL_FIELDS = ISSUE_FIELDS + FINANCIAL_FIELDS


def run_extraction(docs: dict[str, Document], specs: list[FieldSpec] = ALL_FIELDS) -> list[FieldResult]:
    return [extract_field(s, docs) for s in specs]


def to_record(r: FieldResult, docs: dict[str, Document], with_bbox: bool = False) -> dict:
    """Shape matches contracts/api.md ExtractedField."""
    v = r.value
    # Full precision: rounding is a display concern only (package rule: calculate on unrounded values).
    value = (format(v.normalize(), "f") if isinstance(v, Decimal) else str(v)) if v is not None else None
    cites = []
    for c in r.candidates:
        cite = {"doc_id": c.doc_id, "page": c.page, "snippet": c.snippet, "raw": c.raw}
        if with_bbox:
            cite["bbox"] = locate(docs[c.doc_id], c.page, c.raw)
        cites.append(cite)
    return {
        "field_id": r.spec.field_id, "label": r.spec.label, "section": r.spec.section,
        "period": r.spec.period, "value": value, "unit": r.spec.unit,
        "confidence": round(r.confidence(), 2), "citations": cites, "conflict": r.conflict,
        "critical": r.spec.critical, "review": "PENDING",
    }
