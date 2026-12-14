"""Reconcile the engine against the bank's validated working (.xlsx) and prior IC note (.docx).

Data document: "Formula mismatch with validated working -> show reconciliation difference and require
review." Also reports defects in those reference files (broken formulas, unrelated sheets, internal
inconsistencies, copy errors), because a prior note is a reference, not evidence.
Runs locally only: the reference files are confidential.
"""
from __future__ import annotations

import json
import re
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal
from pathlib import Path

MAP = json.loads(Path(__file__).with_name("au_ipo_working_map.json").read_text(encoding="utf-8"))


def _d(x) -> Decimal | None:
    if x is None or isinstance(x, bool):
        return None
    try:
        return Decimal(str(x).replace(",", "").strip())
    except Exception:
        return None


def verdict(ours: Decimal | None, theirs: Decimal | None) -> tuple[str, str]:
    if ours is None or theirs is None:
        return "NOT_COMPARABLE", "value missing on one side"
    if abs(ours - theirs) <= Decimal("0.000001"):
        return "MATCH", ""
    exp = theirs.as_tuple().exponent   # keep trailing zeros: "36.00" means 2 dp
    places = max(0, -exp) if isinstance(exp, int) else 0
    q = Decimal(1).scaleb(-places)
    if ours.quantize(q, ROUND_HALF_UP) == theirs:
        return "ROUNDING", f"reference shows {places} dp; engine value rounds to it"
    if ours.quantize(q, ROUND_DOWN) == theirs or (-ours).quantize(q, ROUND_DOWN) == -theirs:
        return "TRUNCATION", f"reference truncates to {places} dp instead of rounding"
    return "MISMATCH", f"difference {ours - theirs:+.6f}"


def reconcile_working(path: Path, values: dict) -> tuple[list[dict], list[dict]]:
    import openpyxl
    wb_v = openpyxl.load_workbook(path, data_only=True)
    wb_f = openpyxl.load_workbook(path, data_only=False)
    sheet = next((s for s in wb_v.sheetnames if s.strip() == MAP["sheet"]), None)
    items, defects = [], []
    if sheet:
        ws = wb_v[sheet]
        for m in MAP["cells"]:
            theirs = _d(ws[m["cell"]].value)
            if theirs is not None and m.get("scale"):
                theirs *= Decimal(m["scale"])
            ours = _d(values.get(m["key"]))
            v, why = verdict(ours, theirs)
            if v == "MISMATCH" and m.get("method_note"):
                v, why = "METHOD_DIFF", m["method_note"]
            items.append({"source": f"{path.name} › {sheet.strip()}!{m['cell']}", "item": m["label"], "key": m["key"],
                          "ours": None if ours is None else str(ours), "theirs": None if theirs is None else str(theirs),
                          "verdict": v, "explanation": why})
    # broken formulas: formula cells whose cached value is an Excel error
    broken = []
    for ws in wb_f.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if isinstance(c.value, str) and c.value.startswith("=") and "#REF!" in c.value:
                    broken.append(f"{ws.title.strip()}!{c.coordinate}")
    if broken:
        defects.append({"file": path.name, "kind": "BROKEN_FORMULA", "severity": "HIGH",
                        "detail": f"{len(broken)} formulas reference deleted cells (#REF!), e.g. {', '.join(broken[:6])}",
                        "cells": broken})
    expected = {"ipo working", "ipo summary"}
    extra = [s for s in wb_f.sheetnames if s.strip().lower() not in expected]
    if extra:
        defects.append({"file": path.name, "kind": "UNRELATED_SHEETS", "severity": "MEDIUM",
                        "detail": f"Sheets outside the IPO working template: {', '.join(extra)}. Review for unrelated or "
                                  "personal data before circulating."})
    return items, defects


def _num_cell(s: str) -> Decimal | None:
    s = s.strip().replace(",", "")
    neg = s.startswith("(") and s.rstrip("%").endswith(")")
    s = s.strip("()%")
    try:
        v = Decimal(s)
    except Exception:
        return None
    return -v if neg else v


def reconcile_note(path: Path, values: dict) -> tuple[list[dict], list[dict]]:
    import docx
    doc = docx.Document(path)
    items, defects = [], []
    keymap = {"revenue": "revenue", "pat": "pat", "ebidta": "ebitda", "ebitda": "ebitda",
              "ebidta margin": "ebitda_margin", "ebitda margin": "ebitda_margin", "pat margin": "pat_margin",
              "roe(%)": "roe", "roe (%)": "roe", "total equity": "total_equity"}
    periods = {"june 30, 2026": "q1", "2026": "fy26", "2025": "fy25", "2024": "fy24"}
    for t in doc.tables:
        head = [c.text.strip().lower() for c in t.rows[0].cells]
        if head and head[0] == "particulars" and any(h in periods for h in head[1:]):
            cols = {i: periods[h] for i, h in enumerate(head) if h in periods}
            for r in t.rows[1:]:
                cells = [c.text.strip() for c in r.cells]
                key = keymap.get(cells[0].lower())
                if not key:
                    continue
                for i, p in cols.items():
                    theirs = _num_cell(cells[i]) if i < len(cells) else None
                    ours = _d(values.get(f"{key}_{p}"))
                    if theirs is None or ours is None:
                        continue
                    v, why = verdict(ours, theirs)
                    items.append({"source": f"{path.name} › Key financials", "item": f"{cells[0]} {p.upper()}",
                                  "key": f"{key}_{p}", "ours": str(ours), "theirs": str(theirs), "verdict": v, "explanation": why})
        # copy error: two numeric columns identical on every row
        if len(t.rows) >= 4 and len(t.columns) >= 3:
            grid = [[c.text.strip().rstrip("%") for c in r.cells] for r in t.rows[1:]]
            ncol = len(grid[0])
            for a in range(1, ncol):
                for b in range(a + 1, ncol):
                    col_a = [g[a] for g in grid if a < len(g)]
                    col_b = [g[b] for g in grid if b < len(g)]
                    same = sum(1 for x, y in zip(col_a, col_b) if x == y)
                    numeric = all(_num_cell(x) is not None for x in col_a + col_b)
                    # identical on all rows but at most one (the issuer's own row is often typed separately)
                    if numeric and len(col_a) >= 4 and same >= len(col_a) - 1:
                        defects.append({"file": path.name, "kind": "COPY_ERROR", "severity": "MEDIUM",
                                        "detail": f"Table '{t.rows[0].cells[0].text.strip()}': columns "
                                                  f"'{t.rows[0].cells[a].text.strip()}' and '{t.rows[0].cells[b].text.strip()}' "
                                                  f"are identical on {same} of {len(col_a)} rows (likely a copy-paste error)."})
    # internal inconsistency: P/E quoted differently in narrative vs annexure
    text = "\n".join(p.text for p in doc.paragraphs)
    pes = sorted({m.group(1) for m in re.finditer(r"(\d{2,3}\.\d{2})\s*x?\s*(?:PE|P/E)", text)} |
                 {m.group(1) for m in re.finditer(r"at Upper End of the Price\s+[\d.]+\s+(\d{2,3}\.\d{2})", text)})
    if len(pes) > 1:
        defects.append({"file": path.name, "kind": "INTERNAL_INCONSISTENCY", "severity": "MEDIUM",
                        "detail": f"P/E at the upper band is stated as {' and '.join(pes)} in different parts of the note. "
                                  + (f"Engine: {Decimal(str(values['pe_upper'])).quantize(Decimal('0.01'))} (RHP diluted EPS)."
                                     if values.get("pe_upper") is not None else "Engine P/E unavailable (input missing).")})
    return items, defects


def reconcile(data_root: Path, values: dict) -> dict | None:
    folder = data_root / "04 Expected Output"
    if not folder.exists():
        return None
    items, defects, files = [], [], []
    for x in folder.glob("*.xlsx"):
        i, d = reconcile_working(x, values); items += i; defects += d; files.append(x.name)
    for x in folder.glob("*.docx"):
        i, d = reconcile_note(x, values); items += i; defects += d; files.append(x.name)
    summary = {}
    for it in items:
        summary[it["verdict"]] = summary.get(it["verdict"], 0) + 1
    return {"files": files, "items": items, "defects": defects, "summary": summary}
