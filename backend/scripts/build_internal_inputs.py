"""Build data/internal_inputs.json (git-ignored) for the limit checks, entirely from local files.

Sources, best first:
  1. CME slide (rank 4, internal):      limit percentages and their base (net worth / paid-up capital & reserves)
  2. Prior IC note (rank 6, reference): base amounts and current exposure, because the CME slide is redacted
Every value records its source. Values from rank 6 are flagged so the reviewer confirms them with Treasury.
Prints METADATA ONLY (which items were found, from where), never the figures.
"""
import json
import re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import docx
from pptx import Presentation

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "uc2"
OUT = ROOT / "data" / "internal_inputs.json"

KEYS = {  # limit key -> patterns that identify it in a header / row label
    "direct_cme": r"direct",
    "single_scrip": r"single\s*(scrip|issuer|company)",
    "mainboard_total": r"total\s*main\s*board|main\s*board\s*exposure",
    "sme": r"\bSME\b|investment\s*limit\s*in\s*IPO",
}
BASES = {"net_worth": r"net\s*worth", "paidup_reserves": r"paid[\s-]*up.*reserves|capital\s*&\s*reserves"}
PCT = re.compile(r"(\d+(?:\.\d+)?)\s*%")
AMT = re.compile(r"\(?\s*([\d,]+(?:\.\d+)?)\s*(?:cr|crs|crore)", re.I)


def num(s: str) -> str | None:
    m = re.search(r"-?[\d,]+(?:\.\d+)?", s or "")
    return str(Decimal(m.group(0).replace(",", ""))) if m else None


def which(text: str, table: dict) -> str | None:
    for k, p in table.items():
        if re.search(p, text or "", re.I):
            return k
    return None


def from_cme() -> dict:
    found = {}
    path = next((DATA / "03_Redacted_Internal_Data").glob("*.pptx"), None)
    if not path:
        return found
    for sh in Presentation(path).slides[0].shapes:
        if not sh.has_table:
            continue
        rows = [[c.text for c in r.cells] for r in sh.table.rows]
        header = rows[0]
        for row in rows[1:]:
            for j, cell in enumerate(row):
                key = which(header[j], KEYS)   # header only: a cell's own wording is not enough to map it
                m = PCT.search(cell)
                if not key and re.search(r"capital\s*market|\bCME\b|regulatory", header[j] + " " + row[1], re.I):
                    key = "overall_cme"   # overall capital-market limit: recorded for information, not a direct-limit input
                if key and m and key not in found:
                    found[key] = {"pct": m.group(1), "base": which(cell, BASES) or which(header[j], BASES),
                                  "source": f"CME slide ({path.name}), col {j + 1}", "rank": 4}
    return found


def from_prior_note() -> dict:
    """Limits table of the sample IC note: Limits | Narration | Amt | Current exposure | Available | Application."""
    out = {}
    path = next((DATA / "04 Expected Output").glob("*.docx"), None)
    if not path:
        return out
    for t in docx.Document(path).tables:
        head = [c.text.strip().lower() for c in t.rows[0].cells]
        if not (head and head[0].startswith("limits") and any("current" in h for h in head)):
            continue
        cur_col = next(i for i, h in enumerate(head) if "current" in h)
        for r in t.rows[1:]:
            cells = [c.text for c in r.cells]
            key = which(cells[0], KEYS)
            narr = cells[1]
            if not key or key in out or not PCT.search(narr):   # skip section-heading rows
                continue
            out[key] = {"pct": (PCT.search(narr) or [None, None])[1], "base": which(narr, BASES),
                        "base_amount": num(AMT.search(narr).group(1)) if AMT.search(narr) else None,
                        "current": num(cells[cur_col]) or "0",
                        "source": f"Prior IC note ({path.name}), limits table", "rank": 6}
    return out


if __name__ == "__main__":
    cme, prior = from_cme(), from_prior_note()
    limits, report = {}, []
    for key in KEYS:
        c, p = cme.get(key, {}), prior.get(key, {})
        pct = c.get("pct") or p.get("pct")
        base_kind = c.get("base") or p.get("base")
        base_amt = p.get("base_amount")
        current = p.get("current")
        if not (pct and base_amt and current is not None):
            report.append(f"  {key:16} INCOMPLETE  pct={'CME' if c.get('pct') else ('note' if p.get('pct') else 'missing')} "
                          f"base={'note' if base_amt else 'missing'} current={'note' if current is not None else 'missing'}")
            continue
        limit_cr = Decimal(pct) / 100 * Decimal(base_amt)
        limits[key] = {
            "limit_cr": str(limit_cr), "current_cr": current, "pct": pct, "base": base_kind, "base_cr": base_amt,
            "sources": {"pct": c.get("source") or p.get("source"), "base_cr": p.get("source"), "current_cr": p.get("source")},
            "min_rank": max(c.get("rank", 6) if c.get("pct") else 6, 6),
            "weak_source": True,   # base and current exposure come from a prior note: Treasury must confirm
        }
        report.append(f"  {key:16} OK  pct from {'CME (rank 4)' if c.get('pct') else 'prior note (rank 6)'}, "
                      f"base={base_kind}, base & current exposure from prior note (rank 6)")
        if c.get("pct") and p.get("pct") and Decimal(c["pct"]) != Decimal(p["pct"]):
            limits[key]["pct_conflict"] = True
            report.append(f"  {key:16} WARNING: CME % and prior-note % differ")
    OUT.write_text(json.dumps({"_note": "LOCAL ONLY. Built by scripts/build_internal_inputs.py. Confirm with Treasury.",
                               "built_at": datetime.now(timezone.utc).isoformat(), "limits": limits},
                              indent=1), encoding="utf-8")
    if "overall_cme" in cme:
        oc = cme["overall_cme"]
        limits_info = {"overall_cme": {"pct": oc["pct"], "base": oc["base"], "source": oc["source"]}}
        data = json.loads(OUT.read_text(encoding="utf-8"))
        data["info"] = limits_info
        OUT.write_text(json.dumps(data, indent=1), encoding="utf-8")
        report.append("  overall_cme      recorded from CME slide (information; not used for the direct limit)")
    print(f"CME slide: limit % found for {sorted(cme)}; prior note: rows found for {sorted(prior)}")
    print("\n".join(report))
    print(f"written {OUT.relative_to(ROOT)} (git-ignored)")
