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
            "explanation": explanation, "inputs": inputs, "review": "PENDING", "evidence": None,
            "basis": rule.get("basis"), "basis_type": rule.get("basis_type")}


def evidence_status(m: dict | None) -> str:
    if not m or not m.get("page"):
        return "NOT_FOUND"
    return "AMBIGUOUS" if m.get("candidates") else "LOCATED"


def _apply_evidence(rec: dict, m: dict | None, doc_id: str | None) -> dict:
    """Attach policy evidence. A threshold not found in the policy blocks the conclusion (package rule)."""
    st = evidence_status(m)
    if st == "NOT_FOUND":
        rec["policy_ref"] = "Not located in the policy extract"
        rel = (m or {}).get("related")
        if rel:
            rec["policy_ref"] += (f"; related wording on p.{rel['page']}, line {rel['line']}"
                                  + (" (passage mentions SME issues: reviewer to confirm it applies)" if rel["sme_section"] else ""))
        if rec["status"] in ("PASS", "FAIL", "CONDITIONAL"):
            rec["explanation"] = (f"Computed result would be {rec['status']}, but the threshold was not found in the "
                                  f"policy extract, so the conclusion is blocked. " + rec["explanation"])
            rec["status"] = "MANUAL_REVIEW"
    else:
        where = f"Policy extract p.{m['page']}, lines {m['lines'][0]}–{m['lines'][1]}"
        # Only multi-level numbers (e.g. 8.6): a bare "1" in a table-shaped extract is usually a row number.
        if m.get("clause") and "." in m["clause"]:
            where += f" (under {m['clause']})"
        if st == "AMBIGUOUS":
            where += f"; similar text also on {', '.join(m['candidates'])}"
        rec["policy_ref"] = where
    rec["evidence"] = {"status": st, "doc_id": doc_id, "page": (m or {}).get("page"), "lines": (m or {}).get("lines"),
                       "bbox": (m or {}).get("bbox"), "ocr_conf": (m or {}).get("conf")}
    return rec


def parse_rating(text: str) -> tuple[str | None, str | None]:
    import re
    m = re.search(r"\b(AAA|AA|A|BBB|BB|B|C|D)([+-]?)\s*/\s*(\w+)", text or "")
    return (m.group(1) + m.group(2), m.group(3).capitalize()) if m else (None, None)


def evaluate(calc: Calc, internal: dict | None, policy_index: dict | None = None) -> list[dict]:
    out = _evaluate(calc, internal)
    if policy_index:
        doc_id = policy_index["document"]["doc_id"]
        for rec in out:
            _apply_evidence(rec, policy_index["matches"].get(rec["test_id"][2:]), doc_id)
    else:
        for rec in out:
            rec["policy_ref"] = "Policy extract not loaded (restricted, never in the demo): threshold taken from the rule source only"
    return out


def _evaluate(calc: Calc, internal: dict | None) -> list[dict]:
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
            ok = v >= limit if kind == "min" else (v < limit if r.get("strict") else v <= limit)
            head = (v - limit) if kind == "min" else (limit - v)
            out.append(_rec(r, _show(v, r["unit"]), "PASS" if ok else "FAIL",
                            f"{'Headroom' if ok else 'Breach by'} {_show(abs(head), r['unit'])}.", [r["metric"]]))
        elif kind == "concentration":
            # Cumulative rule: this allotment PLUS what the bank already holds in the same industry/group.
            v, limit = calc.get(r["metric"]), Decimal(r["max"])
            held = (internal or {}).get("industry_group_held_cr")
            if v is None:
                out.append(_rec(r, "—", "MANUAL_REVIEW", "Input missing: automated conclusion blocked.", [r["metric"]]))
            elif v > limit:
                out.append(_rec(r, _show(v, r["unit"]), "FAIL", f"This allotment alone breaches the cap by {_show(v - limit, r['unit'])}.", [r["metric"]]))
            elif held is None:
                out.append(_rec(r, f"{_show(v, r['unit'])} + existing holdings", "MANUAL_REVIEW",
                                f"This allotment alone uses {_show(v, r['unit'])}, leaving {_show(limit - v, r['unit'])} for existing holdings in the "
                                "same industry/group. Existing holdings are not in the data package: Treasury must confirm them.", [r["metric"]]))
            else:
                total = v + Decimal(held)
                ok = total <= limit
                out.append(_rec(r, _show(total, r["unit"]), "PASS" if ok else "FAIL",
                                f"Existing {_show(Decimal(held), r['unit'])} + this allotment {_show(v, r['unit'])}. "
                                f"{'Headroom' if ok else 'Breach by'} {_show(abs(limit - total), r['unit'])}.", [r["metric"]]))
        elif kind == "stop_loss":
            sl, price = calc.get(r["metric"]), calc.get("price_band_upper")
            if sl is None or price is None:
                out.append(_rec(r, "—", "MANUAL_REVIEW", "Input missing: automated conclusion blocked.", [r["metric"]]))
            else:
                out.append(_rec(r, f"₹{fmt(sl)} per share; exit level ₹{fmt(price - sl)}", "PASS",
                                "Stop-loss level is set for an acquisition at the upper band. It is a monitoring control after allotment.", [r["metric"]]))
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
            notes = []
            if status == "PASS" and avail - app < limit_amt * Decimal("0.02"):
                status = "CONDITIONAL"
                notes.append("headroom after this bid is under 2% of the limit")
            if status == "PASS" and lim.get("weak_source"):
                status = "CONDITIONAL"
                notes.append("limit base / current exposure taken from a prior note: Treasury to confirm as of today")
            base = {"net_worth": "net worth", "paidup_reserves": "paid-up capital & reserves"}.get(lim.get("base"), lim.get("base") or "base")
            expl = (f"Limit {lim.get('pct')}% of {base} (₹{fmt(Decimal(lim['base_cr']))} Cr) = ₹{fmt(limit_amt)} Cr; "
                    f"current ₹{fmt(current)} Cr; available ₹{fmt(avail)} Cr; headroom after bid ₹{fmt(avail - app)} Cr."
                    if lim.get("base_cr") else
                    f"Limit ₹{fmt(limit_amt)} Cr, current ₹{fmt(current)} Cr, headroom after ₹{fmt(avail - app)} Cr.")
            if notes:
                expl += " Conditional: " + "; ".join(notes) + "."
            rec = _rec(r, f"Bid ₹{app.quantize(Decimal('0.01')):,} Cr vs available ₹{avail.quantize(Decimal('0.01')):,} Cr", status, expl,
                       ["proposed_application_cr"])
            rec["limit_inputs"] = {k: lim.get(k) for k in ("limit_cr", "current_cr", "pct", "base", "base_cr", "sources", "weak_source")}
            out.append(rec)
    return out
