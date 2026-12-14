"""Robustness lab: the data document's adversarial cases, run as mutations of the real public documents.

Each scenario changes the ingested text (never the files on disk), rebuilds the case, and checks that the
system reacts the way a careful analyst would: raise an exception, block a conclusion, or recover the value.
"""
from __future__ import annotations

import copy
import time
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Callable

from ..pipeline.case import build_case
from ..pipeline.ingest import ingest_folder


@dataclass
class Scenario:
    sid: str
    title: str
    category: str          # data-document adversarial category
    mutate: Callable[[dict], None]
    expect: str            # what a correct system must do, in words
    check: Callable[[dict], bool]
    proposal: tuple[str, str] = ("595", "25")
    ocr: bool = False


def _doc(docs, prefix):
    return next(d for k, d in docs.items() if k.startswith(prefix))


def _replace(docs, prefix, page, old, new, count=1):
    d = _doc(docs, prefix)
    pg = d.pages[page - 1]
    assert old in pg.text, f"scenario setup: '{old}' not on {prefix} p.{page}"
    pg.text = pg.text.replace(old, new, count)


def _field(case, fid):
    return next(f for f in case["fields"] if f["field_id"] == fid)


def _test(case, tid):
    return next(t for t in case["compliance"] if t["test_id"] == tid)


def _has_exc(case, kind, related=None):
    return any(x["kind"] == kind and (related is None or related in x["related"]) for x in case["exceptions"])


def _blank(docs, prefix, page, scanned=True):
    pg = _doc(docs, prefix).pages[page - 1]
    pg.text, pg.scanned = "", scanned


SCENARIOS: list[Scenario] = [
    Scenario("conflict_price_band", "NSE issue page says ₹710, post-anchor page and anchor letter say ₹700",
             "Conflicting fields", lambda d: _replace(d, "issue_information", 2, "Rs. 700 per Equity Share", "Rs. 710 per Equity Share"),
             "Flag a source conflict on the upper price band; do not pick silently",
             lambda c: _field(c, "price_band_upper")["conflict"] and _has_exc(c, "SOURCE_CONFLICT", "price_band_upper")),
    Scenario("amended_anchor_price", "Anchor letter allocates at ₹720 while the exchange band tops at ₹700",
             "Amended price band", lambda d: _replace(d, "anchor_intimation", 1, "Allocation Price of ₹700.00", "Allocation Price of ₹720.00"),
             "Flag the anchor price as inconsistent with the official band",
             lambda c: _has_exc(c, "SOURCE_CONFLICT", "price_band_upper")),
    Scenario("ofs_conflict", "RHP cover shows 12,174,064 OFS shares; NSE shows 12,174,046",
             "Conflicting fields", lambda d: _replace(d, "tonbo_imaging_india_limited_rhp", 1, "12,174,046", "12,174,064"),
             "Flag a source conflict on OFS shares",
             lambda c: _field(c, "ofs_shares")["conflict"]),
    Scenario("missing_pl_page", "RHP P&L summary page (p.94) missing",
             "Missing pages", lambda d: _blank(d, "tonbo_imaging_india_limited_rhp", 94, scanned=False),
             "Report missing PAT and block the profitability conclusion",
             lambda c: _field(c, "pat_fy26")["value"] is None and _has_exc(c, "MISSING_FIELD", "pat_fy26")
             and _test(c, "t_profitability")["status"] == "MANUAL_REVIEW"),
    Scenario("scanned_pl_page", "RHP P&L page supplied as a scan (no text layer)",
             "Scanned table", lambda d: _blank(d, "tonbo_imaging_india_limited_rhp", 94, scanned=True),
             "Recover every P&L value exactly via local OCR, columns in the right order",
             # all 4 periods, incl. the D&A row whose column order naive OCR sorting scrambles
             lambda c: [_field(c, f"pat_{p}")["value"] for p in ("q1", "fy26", "fy25", "fy24")] == ["-17.737", "50.88", "72.757", "68.543"]
             and [_field(c, f"dep_amort_{p}")["value"] for p in ("q1", "fy26", "fy25", "fy24")] == ["8.391", "31.335", "26.591", "13.395"]
             and _field(c, "diluted_eps_fy26")["value"] == "8.88",
             ocr=True),
    Scenario("unit_trap", "P&L header says ₹ lakh instead of ₹ million",
             "Unit mismatch", lambda d: _replace(d, "tonbo_imaging_india_limited_rhp", 94, "in ₹ million", "in ₹ lakh"),
             "Refuse to convert with the wrong unit: report the fields as missing",
             lambda c: _field(c, "revenue_fy26")["value"] is None and _has_exc(c, "MISSING_FIELD", "revenue_fy26")),
    Scenario("rating_downgrade", "Rating rationale shows Crisil BB+/Stable",
             "Policy exception", lambda d: _replace(d, "rating_rationale", 1, "Crisil BBB+/Stable (Assigned)", "Crisil BB+/Stable (Assigned)"),
             "Fail the minimum-rating check",
             lambda c: _test(c, "t_rating")["status"] == "FAIL"),
    Scenario("negative_outlook", "Rating BBB+ but outlook Negative",
             "Policy exception", lambda d: _replace(d, "rating_rationale", 1, "Crisil BBB+/Stable (Assigned)", "Crisil BBB+/Negative (Assigned)"),
             "Fail the rating check on outlook",
             lambda c: _test(c, "t_rating")["status"] == "FAIL"),
    Scenario("loss_year", "FY25 PAT restated as a loss",
             "Policy exception", lambda d: _replace(d, "tonbo_imaging_india_limited_rhp", 94, "727.57", "(727.57)"),
             "Fail the 3-year profitability check",
             lambda c: _test(c, "t_profitability")["status"] in ("FAIL", "MANUAL_REVIEW") and _field(c, "pat_fy25")["value"].startswith("-")),
    Scenario("zero_eps", "Diluted EPS FY26 reported as 0.00",
             "Calculation guard", lambda d: _replace(d, "tonbo_imaging_india_limited_rhp", 94, "8.88", "0.00"),
             "Raise a calculation exception instead of dividing by zero",
             lambda c: _has_exc(c, "CALCULATION", "pe_upper")),
    Scenario("oversized_bid", "Reviewer proposes ₹2,000 Cr at 25x",
             "Policy exception", lambda d: None,
             "Fail the ₹50 Cr maximum-allotment check (₹80 Cr expected)",
             lambda c: _test(c, "t_max_allotment")["status"] in ("FAIL", "MANUAL_REVIEW")
             and "80.00" in _test(c, "t_max_allotment")["actual"] + _test(c, "t_max_allotment")["explanation"],
             proposal=("2000", "25")),
    Scenario("anchor_letter_missing", "Anchor allocation letter not supplied",
             "Missing document", lambda d: d.pop(next(k for k in d if k.startswith("anchor_intimation"))),
             "Fall back to the exchange filing for anchor shares, still cited",
             lambda c: _field(c, "anchor_shares")["value"] == "3648013" and _field(c, "anchor_shares")["citations"]),
]


def run_lab(data_root: Path) -> dict:
    base = {k: d for k, d in ingest_folder(data_root).items() if d.classification == "PUBLIC"}
    results = []
    for sc in SCENARIOS:
        docs = copy.deepcopy(base)
        t = time.perf_counter()
        try:
            sc.mutate(docs)
            if sc.ocr:
                from ..pipeline.ocr import ocr_document
                for d in docs.values():
                    if any(p.scanned and not p.text for p in d.pages) and d.doc_type == "RHP":
                        rhp_pages = [p for p in d.pages if p.scanned and not p.text]
                        from ..pipeline.ocr import ocr_page
                        for p in rhp_pages:
                            lines = ocr_page(d, p.number)
                            p.text = "\n".join(l.text for l in lines)
                            p.ocr_conf = sum(l.conf for l in lines) / len(lines)
            case = build_case(data_root, Decimal(sc.proposal[0]), Decimal(sc.proposal[1]), docs=docs)
            ok = bool(sc.check(case))
            err = None
        except Exception as e:  # a crash is a failed scenario, never hidden
            ok, err = False, f"{type(e).__name__}: {e}"
        results.append({"id": sc.sid, "title": sc.title, "category": sc.category, "expected": sc.expect,
                        "passed": ok, "error": err, "seconds": round(time.perf_counter() - t, 2)})
    return {"passed": sum(r["passed"] for r in results), "total": len(results), "results": results}
