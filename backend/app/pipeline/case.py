"""Build one Case (contract shape in contracts/api.md) from the documents in a data folder."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import ROUND_DOWN, Decimal
from pathlib import Path

from ..policy.engine import evaluate
from .calc import Calc, compute
from .extract import run_extraction, to_record
from .ingest import ingest_folder
from .numbers import RUPEES_TO_CRORE, fmt


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def apply_proposal(calc: Calc, application_cr: Decimal | None, oversubscription: Decimal | None) -> None:
    """Reviewer inputs -> expected allotment and holding (sample working's method, lot-rounded down)."""
    calc.fields["proposed_application_cr"] = application_cr
    calc.fields["expected_oversubscription"] = oversubscription
    calc.add("expected_allotment_cr", "Expected allotment", "INR_CR", "application ÷ expected QIB oversubscription",
             ["proposed_application_cr", "expected_oversubscription"], lambda a, o: a / o)

    def shares(allot, price, lot):
        raw = allot * RUPEES_TO_CRORE / price
        return (raw / lot).to_integral_value(rounding=ROUND_DOWN) * lot

    calc.add("expected_allotment_shares", "Expected allotment (shares, whole lots)", "COUNT",
             "rounddown(allotment × 1 Cr ÷ upper price ÷ lot) × lot",
             ["expected_allotment_cr", "price_band_upper", "lot_size"], shares)
    calc.add("expected_holding_pct", "Expected holding of post-issue capital", "PCT",
             "allotted shares ÷ post-issue shares × 100", ["expected_allotment_shares", "post_issue_shares"],
             lambda s, p: s / p * 100)


def _metric_record(m) -> dict:
    # 6 dp keeps exports exact enough for parity checks; the UI rounds for display.
    v = None if m.value is None else (str(int(m.value)) if m.unit == "COUNT" else fmt(m.value, 6))
    return {"metric_id": m.metric_id, "label": m.label, "value": v, "unit": m.unit, "formula": m.formula,
            "inputs": m.inputs, "period": m.period, "exception": m.exception}


def _exceptions(results, calc: Calc, docs) -> list[dict]:
    ex, n = [], 0

    def add(sev, kind, msg, related):
        nonlocal n
        n += 1
        ex.append({"exception_id": f"x{n}", "severity": sev, "kind": kind, "message": msg,
                   "related": related, "resolved": False})

    for r in results:
        if r.conflict:
            vals = "; ".join(f"{c.doc_id} p{c.page}: {c.raw}" for c in r.candidates)
            add("HIGH", "SOURCE_CONFLICT", f"{r.spec.label}: sources disagree ({vals}). Highest-rank source shown; reviewer must confirm.", [r.spec.field_id])
        elif r.value is None:
            add("HIGH" if r.spec.critical else "LOW", "MISSING_FIELD", f"{r.spec.label} not found in any source.", [r.spec.field_id])
    for m in calc.metrics.values():
        if m.exception and not m.exception.startswith("missing input: proposed"):
            add("MEDIUM", "CALCULATION", f"{m.label}: {m.exception}.", [m.metric_id])
    for d in docs.values():
        if d.scanned_pages and d.classification == "PUBLIC":
            add("LOW", "LOW_CONFIDENCE", f"{d.name}: {len(d.scanned_pages)} scanned page(s) need OCR and manual validation.", [d.doc_id])
    if calc.get("pat_margin_fy26") is not None:
        add("LOW", "DEFINITION", "PAT margin: RHP divides by total income, data document divides by revenue. Both shown; reviewer picks basis.",
            ["pat_margin_fy26", "pat_margin_rev_fy26"])
    if not any(d.doc_type == "RHP" for d in docs.values()):
        add("HIGH", "MISSING_FIELD", "No RHP ingested: primary source missing.", [])
    return ex


def _ic_note(f, m) -> list[dict]:
    g = lambda k: f.get(k) if k in f else m.get(k)

    def money(k):
        v = g(k)
        return "—" if v is None else f"₹{fmt(v)} Cr"

    sections = [
        ("Issue Snapshot",
         f"{g('issuer_name')} ({g('symbol')}) is offering {int(g('offer_shares') or 0):,} equity shares of face value "
         f"₹{g('face_value')} through an offer for sale, at a price band of ₹{g('price_band_lower')}–₹{g('price_band_upper')}. "
         f"Issue size {money('issue_size_upper')} at the upper band. Bid lot {g('lot_size')} shares. "
         f"Open {g('issue_open')}, close {g('issue_close')}. BRLMs: {g('brlms')}.",
         ["issuer_name", "offer_shares", "price_band_lower", "price_band_upper", "issue_size_upper", "lot_size"]),
        ("Financial Performance",
         f"Revenue from operations {money('revenue_fy26')} (FY26) vs {money('revenue_fy25')} (FY25) and {money('revenue_fy24')} (FY24). "
         f"PAT {money('pat_fy26')} (FY26), {money('pat_fy25')} (FY25), {money('pat_fy24')} (FY24). "
         f"Q1 FY27 PAT {money('pat_q1')} (unannualised).",
         ["revenue_fy26", "revenue_fy25", "revenue_fy24", "pat_fy26", "pat_fy25", "pat_fy24", "pat_q1"]),
        ("Valuation",
         f"Post-issue market cap {money('mcap_upper')} at the upper band. P/E {fmt(g('pe_upper') or Decimal(0))}x "
         f"(upper) / {fmt(g('pe_lower') or Decimal(0))}x (lower) on FY26 diluted EPS ₹{g('diluted_eps_fy26')}. "
         f"Market cap / FY26 sales {fmt(g('mcap_to_sales') or Decimal(0))}x.",
         ["mcap_upper", "pe_upper", "pe_lower", "diluted_eps_fy26", "mcap_to_sales"]),
        ("Anchor Book",
         f"{int(g('anchor_shares') or 0):,} shares allotted to anchor investors ({money('anchor_value')}), "
         f"{fmt(g('anchor_pct_offer') or Decimal(0))}% of the offer.",
         ["anchor_shares", "anchor_value", "anchor_pct_offer"]),
        ("Credit", f"Long-term rating: {g('credit_rating')}.", ["credit_rating"]),
        ("Recommendation", "_Drafted for the reviewer. The recommendation is a human decision and is not generated._", []),
    ]
    return [{"section_id": f"s{i}", "title": t, "order": i, "body": b, "sources": s, "review": "PENDING"}
            for i, (t, b, s) in enumerate(sections, 1)]


def build_case(data_root: Path, application_cr: Decimal | None = None, oversubscription: Decimal | None = None,
               internal: dict | None = None, include_classes=("PUBLIC",), policy_index: dict | None = None,
               reconcile_refs: bool = False, docs: dict | None = None, use_ai: bool | None = None) -> dict:
    t0 = _now()
    all_docs = docs if docs is not None else ingest_folder(data_root)
    docs = {k: d for k, d in all_docs.items() if d.classification in include_classes}
    results = run_extraction(docs)
    calc = compute({r.spec.field_id: r.value for r in results})
    apply_proposal(calc, application_cr, oversubscription)
    compliance = evaluate(calc, internal, policy_index)
    exceptions = _exceptions(results, calc, docs)
    for t in compliance:
        li = t.get("limit_inputs") or {}
        if li.get("weak_source"):
            exceptions.append({"exception_id": f"x{len(exceptions) + 1}", "severity": "MEDIUM", "kind": "STALE_SOURCE",
                               "message": f"{t['rule']}: limit base and current exposure come from a prior IC note "
                                          "(source rank 6), because the CME slide in the package is redacted. "
                                          "Treasury must confirm current figures.", "related": [t["test_id"]], "resolved": False})
    if policy_index:
        for t in compliance:
            ev = t.get("evidence") or {}
            if ev.get("status") == "NOT_FOUND":
                exceptions.append({"exception_id": f"x{len(exceptions) + 1}", "severity": "MEDIUM", "kind": "POLICY_UNVERIFIED",
                                   "message": f"{t['rule']}: threshold ({t['threshold']}) not found in the policy extract. "
                                              "Reviewer must confirm the governing clause.", "related": [t["test_id"]], "resolved": False})
            elif ev.get("status") == "AMBIGUOUS":
                exceptions.append({"exception_id": f"x{len(exceptions) + 1}", "severity": "LOW", "kind": "POLICY_UNVERIFIED",
                                   "message": f"{t['rule']}: {t['policy_ref']}. Reviewer to confirm which applies.",
                                   "related": [t["test_id"]], "resolved": False})
            if ev.get("ocr_conf") is not None and ev["ocr_conf"] < 0.9:
                exceptions.append({"exception_id": f"x{len(exceptions) + 1}", "severity": "MEDIUM", "kind": "LOW_CONFIDENCE",
                                   "message": f"{t['rule']}: policy evidence OCR confidence {ev['ocr_conf']}.",
                                   "related": [t["test_id"]], "resolved": False})
        pdoc = policy_index["document"]
        docs_meta_extra = [{"doc_id": pdoc["doc_id"], "name": pdoc["name"], "doc_type": "POLICY", "source_rank": 4,
                            "classification": "RESTRICTED", "pages": pdoc["pages"], "ocr": True,
                            "scanned_pages": list(range(1, pdoc["pages"] + 1)), "sha256": pdoc["sha256"],
                            "ingested_at": _now(), "version": "v1",
                            "note": f"OCR locally; mean confidence {policy_index.get('ocr_mean_conf')}"}]
    else:
        docs_meta_extra = []

    statuses = {c["status"] for c in compliance}
    overall = "FAIL" if "FAIL" in statuses else "MANUAL_REVIEW" if "MANUAL_REVIEW" in statuses else (
        "CONDITIONAL" if "CONDITIONAL" in statuses else "PASS")
    fields = [to_record(r, docs) for r in results]
    audit = [{"event_id": f"a{i}", "ts": t0, "actor": "system", "action": "INGEST", "target": d.doc_id,
              "note": f"{d.page_count} pages, sha256 {d.sha256[:12]}…"} for i, d in enumerate(docs.values(), 1)]
    audit.append({"event_id": f"a{len(audit) + 1}", "ts": _now(), "actor": "system", "action": "EXTRACT",
                  "target": "case", "note": f"{sum(r.value is not None for r in results)}/{len(results)} fields found"})
    fval = {r.spec.field_id: r.value for r in results}
    from ..ai.summary import build_summary
    summary = build_summary(docs, use_ai=use_ai)   # docs here are PUBLIC-only (include_classes)
    recon = None
    if reconcile_refs:   # local only: reference files are confidential
        from ..reconcile.reconcile import reconcile
        values = {k: v for k, v in fval.items()} | {k: m.value for k, m in calc.metrics.items()}
        recon = reconcile(data_root, values)
        if recon:
            for it in recon["items"]:
                if it["verdict"] == "MISMATCH":
                    exceptions.append({"exception_id": f"x{len(exceptions) + 1}", "severity": "MEDIUM", "kind": "RECONCILIATION",
                                       "message": f"{it['item']}: engine {it['ours']} vs reference {it['theirs']} ({it['source']}). "
                                                  "Reviewer to confirm which basis applies.", "related": [it["key"]], "resolved": False})
    return {
        "case_id": "tonbo", "issuer": str(fval.get("issuer_name") or "Unknown issuer").title(),
        "issue_type": "Mainboard IPO (Offer for Sale)", "stage": "Post-anchor",
        "overall_status": overall, "open_exceptions": len(exceptions), "updated_at": _now(),
        "proposal": {"application_cr": None if application_cr is None else str(application_cr),
                     "oversubscription": None if oversubscription is None else str(oversubscription),
                     "note": "Reviewer inputs"},
        "documents": [d.meta() for d in docs.values()] + docs_meta_extra,
        "fields": fields,
        "metrics": [_metric_record(m) for m in calc.metrics.values()],
        "compliance": compliance, "exceptions": exceptions,
        "ic_note": _ic_note(fval, {k: v.value for k, v in calc.metrics.items()}),
        "audit": audit,
        "reconciliation": recon,
        "executive_summary": summary,
    }


def load_internal(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
