"""Policy engine: JSON rules in, Compliance Test Records out. Missing inputs block a conclusion."""
from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from ..pipeline.calc import Calc
from ..pipeline.numbers import fmt

RULES_PATH = Path(__file__).with_name("rules.json")
RATING_SCALE = ["AAA", "AA+", "AA", "AA-", "A+", "A", "A-", "BBB+", "BBB", "BBB-", "BB+", "BB", "BB-", "B+", "B", "B-", "C", "D"]


def load_rules() -> dict:
    return json.loads(RULES_PATH.read_text(encoding="utf-8"))


def _show(v: Decimal | None, unit: str) -> str:
    if v is None:
        return "—"
    return {"INR_CR": f"₹{v.quantize(Decimal('0.01')):,} Cr", "PCT": f"{fmt(v)}%", "COUNT": f"{int(v)}"}.get(unit, fmt(v))


def _rec(rule, actual, status, explanation, inputs):
    return {"test_id": f"t_{rule['rule_id']}", "rule": rule["rule"], "policy_ref": rule["policy_ref"],
            "threshold": rule["threshold"], "actual": actual, "status": status,
            "explanation": explanation, "inputs": inputs, "review": "PENDING"}


def parse_rating(text: str) -> tuple[str | None, str | None]:
    import re
    m = re.search(r"\b(AAA|AA|A|BBB|BB|B|C|D)([+-]?)\s*/\s*(\w+)", text or "")
    return (m.group(1) + m.group(2), m.group(3).capitalize()) if m else (None, None)


def evaluate(calc: Calc, internal: dict | None) -> list[dict]:
    out = []
    for r in load_rules()["rules"]:
        kind = r["kind"]
        if kind == "rating_min":
            raw = calc.get("credit_rating")
            grade, outlook = parse_rating(str(raw) if raw else "")
            if grade is None:
                out.append(_rec(r, "—", "MANUAL_REVIEW", "Rating not found in sources.", ["credit_rating"]))
                continue
            ok = RATING_SCALE.index(grade) <= RATING_SCALE.index(r["min_rating"]) and outlook in r["outlook"]
            out.append(_rec(r, str(raw), "PASS" if ok else "FAIL",
                            f"{grade} / {outlook} vs minimum {r['min_rating']} with {', '.join(r['outlook'])} outlook.",
                            ["credit_rating"]))
        elif kind in ("min", "max"):
            v = calc.get(r["metric"])
            if v is None:
                out.append(_rec(r, "—", "MANUAL_REVIEW", "Input missing: automated conclusion blocked.", [r["metric"]]))
                continue
            limit = Decimal(r[kind])
            ok = v >= limit if kind == "min" else v <= limit
            head = (v - limit) if kind == "min" else (limit - v)
            out.append(_rec(r, _show(v, r["unit"]), "PASS" if ok else "FAIL",
                            f"{'Headroom' if ok else 'Breach by'} {_show(abs(head), r['unit'])}.", [r["metric"]]))
        elif kind == "manual":
            out.append(_rec(r, "Not verified", "MANUAL_REVIEW", r["reason"], []))
        elif kind == "limit":
            lim = (internal or {}).get("limits", {}).get(r["limit_key"])
            app = calc.get("proposed_application_cr")
            if not lim or app is None:
                out.append(_rec(r, "—", "MANUAL_REVIEW",
                                "Needs internal limit and current exposure (local CME input). Conclusion blocked.", []))
                continue
            limit_amt, current = Decimal(lim["limit_cr"]), Decimal(lim["current_cr"])
            avail = limit_amt - current
            status = "PASS" if app <= avail else "FAIL"
            if status == "PASS" and avail - app < limit_amt * Decimal("0.02"):
                status = "CONDITIONAL"
            out.append(_rec(r, f"Application ₹{fmt(app)} Cr vs available ₹{fmt(avail)} Cr", status,
                            f"Limit ₹{fmt(limit_amt)} Cr, current ₹{fmt(current)} Cr, headroom after ₹{fmt(avail - app)} Cr.",
                            ["proposed_application_cr"]))
    return out
