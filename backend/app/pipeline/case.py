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


EXTRACTION_KINDS = {"SOURCE_CONFLICT", "MISSING_FIELD", "LOW_CONFIDENCE", "INGEST_ERROR"}


def _exc(sev, kind, msg, related) -> dict:
    return {"exception_id": "", "severity": sev, "kind": kind, "message": msg, "related": related, "resolved": False}


def _extraction_exceptions(results, docs, ingest_errors) -> list[dict]:
    ex = []
    for r in results:
        if r.conflict:
            vals = "; ".join(f"{c.doc_id} p{c.page}: {c.raw}" for c in r.candidates)
            ex.append(_exc("HIGH", "SOURCE_CONFLICT", f"{r.spec.label}: sources disagree ({vals}). Highest-rank source shown; reviewer must confirm.", [r.spec.field_id]))
        elif r.value is None:
            ex.append(_exc("HIGH" if r.spec.critical else "LOW", "MISSING_FIELD", f"{r.spec.label} not found in any source.", [r.spec.field_id]))
    for d in docs.values():
        if d.scanned_pages and d.classification == "PUBLIC":
            ex.append(_exc("LOW", "LOW_CONFIDENCE", f"{d.name}: {len(d.scanned_pages)} scanned page(s) need OCR and manual validation.", [d.doc_id]))
    if not any(d.doc_type == "RHP" for d in docs.values()):
        ex.append(_exc("HIGH", "MISSING_FIELD", "No RHP ingested: primary source missing.", []))
    for e in ingest_errors:
        ex.append(_exc("HIGH", "INGEST_ERROR", f"{e['name']} could not be read ({e['error']}). It was skipped.", []))
    return ex


def _derived_exceptions(calc: Calc, compliance: list[dict], policy_index: dict | None, recon: dict | None) -> list[dict]:
    ex = []
    for m in calc.metrics.values():
        if m.exception and not m.exception.startswith("missing input: proposed"):
            ex.append(_exc("MEDIUM", "CALCULATION", f"{m.label}: {m.exception}.", [m.metric_id]))
    if calc.get("pat_margin_fy26") is not None:
        ex.append(_exc("LOW", "DEFINITION", "PAT margin: RHP divides by total income, data document divides by revenue. "
                       "Both shown; reviewer picks basis.", ["pat_margin_fy26", "pat_margin_rev_fy26"]))
    for t in compliance:
        if (t.get("limit_inputs") or {}).get("weak_source"):
            ex.append(_exc("MEDIUM", "STALE_SOURCE", f"{t['rule']}: limit base and current exposure come from a prior IC note "
                           "(source rank 6), because the CME slide in the package is redacted. Treasury must confirm current figures.",
                           [t["test_id"]]))
    if policy_index:
        for t in compliance:
            ev = t.get("evidence") or {}
            if ev.get("status") == "NOT_FOUND":
                ex.append(_exc("MEDIUM", "POLICY_UNVERIFIED", f"{t['rule']}: threshold ({t['threshold']}) not found in the policy "
                               "extract. Reviewer must confirm the governing clause.", [t["test_id"]]))
            elif ev.get("status") == "AMBIGUOUS":
                ex.append(_exc("LOW", "POLICY_UNVERIFIED", f"{t['rule']}: {t['policy_ref']}. Reviewer to confirm which applies.", [t["test_id"]]))
            if ev.get("ocr_conf") is not None and ev["ocr_conf"] < 0.9:
                ex.append(_exc("MEDIUM", "LOW_CONFIDENCE", f"{t['rule']}: policy evidence OCR confidence {ev['ocr_conf']}.", [t["test_id"]]))
    for it in (recon or {}).get("items", []):
        if it["verdict"] == "MISMATCH":
            ex.append(_exc("MEDIUM", "RECONCILIATION", f"{it['item']}: engine {it['ours']} vs reference {it['theirs']} ({it['source']}). "
                           "Reviewer to confirm which basis applies.", [it["key"]]))
    return ex


def _ic_note(f, m) -> list[dict]:
    g = lambda k: f.get(k) if f.get(k) is not None else m.get(k)

    def money(k):
        v = g(k)
        return "—" if not isinstance(v, Decimal) else (f"(₹{fmt(-v)} Cr)" if v < 0 else f"₹{fmt(v)} Cr")

    def num(k, suffix=""):
        v = g(k)
        return "—" if not isinstance(v, Decimal) else f"{fmt(v)}{suffix}"

    def count(k):
        v = g(k)
        return "—" if not isinstance(v, Decimal) else f"{int(v):,}"

    def text(k):
        v = g(k)
        return "—" if v is None else str(v)

    sections = [
        ("Issue Snapshot",
         f"{text('issuer_name')} ({text('symbol')}) is offering {count('offer_shares')} equity shares of face value "
         f"₹{text('face_value')} through an offer for sale, at a price band of ₹{text('price_band_lower')}–₹{text('price_band_upper')}. "
         f"Issue size {money('issue_size_upper')} at the upper band. Bid lot {text('lot_size')} shares. "
         f"Open {text('issue_open')}, close {text('issue_close')}. BRLMs: {text('brlms')}.",
         ["issuer_name", "offer_shares", "price_band_lower", "price_band_upper", "issue_size_upper", "lot_size"]),
        ("Financial Performance",
         f"Revenue from operations {money('revenue_fy26')} (FY26) vs {money('revenue_fy25')} (FY25) and {money('revenue_fy24')} (FY24). "
         f"PAT {money('pat_fy26')} (FY26), {money('pat_fy25')} (FY25), {money('pat_fy24')} (FY24). "
         f"Q1 FY27 PAT {money('pat_q1')} (unannualised).",
         ["revenue_fy26", "revenue_fy25", "revenue_fy24", "pat_fy26", "pat_fy25", "pat_fy24", "pat_q1"]),
        ("Valuation",
         f"Post-issue market cap {money('mcap_upper')} at the upper band. P/E {num('pe_upper', 'x')} "
         f"(upper) / {num('pe_lower', 'x')} (lower) on FY26 diluted EPS ₹{text('diluted_eps_fy26')}. "
         f"Market cap / FY26 sales {num('mcap_to_sales', 'x')}.",
         ["mcap_upper", "pe_upper", "pe_lower", "diluted_eps_fy26", "mcap_to_sales"]),
        ("Anchor Book",
         f"{count('anchor_shares')} shares allotted to anchor investors ({money('anchor_value')}), "
         f"{num('anchor_pct_offer', '%')} of the offer.",
         ["anchor_shares", "anchor_value", "anchor_pct_offer"]),
        ("Credit", f"Long-term rating: {text('credit_rating')}.", ["credit_rating"]),
        ("Recommendation", "_Drafted for the reviewer. The recommendation is a human decision and is not generated._", []),
    ]
    return [{"section_id": f"s{i}", "title": t, "order": i, "body": b, "sources": s, "review": "PENDING"}
            for i, (t, b, s) in enumerate(sections, 1)]


def _policy_doc_meta(policy_index: dict) -> dict:
    pdoc = policy_index["document"]
    return {"doc_id": pdoc["doc_id"], "name": pdoc["name"], "doc_type": "POLICY", "source_rank": 4,
            "classification": "RESTRICTED", "pages": pdoc["pages"], "ocr": True,
            "scanned_pages": list(range(1, pdoc["pages"] + 1)), "sha256": pdoc["sha256"],
            "ingested_at": _now(), "version": "v1", "note": f"OCR locally; mean confidence {policy_index.get('ocr_mean_conf')}"}


def extract_base(data_root: Path, include_classes=("PUBLIC",), docs: dict | None = None, use_ai: bool | None = None,
                 policy_index: dict | None = None) -> dict:
    """Everything that depends only on the documents. Runs once; reviewer actions never re-run it."""
    t0 = _now()
    errors: list[dict] = []
    all_docs = docs if docs is not None else ingest_folder(data_root, errors=errors)
    docs = {k: d for k, d in all_docs.items() if d.classification in include_classes}
    results = run_extraction(docs)
    values = {r.spec.field_id: r.value for r in results}
    audit = [{"event_id": f"s{i}", "ts": t0, "actor": "system", "action": "INGEST", "target": d.doc_id,
              "note": f"{d.page_count} pages, sha256 {d.sha256[:12]}…"} for i, d in enumerate(docs.values(), 1)]
    audit.append({"event_id": f"s{len(audit) + 1}", "ts": _now(), "actor": "system", "action": "EXTRACT",
                  "target": "case", "note": f"{sum(v is not None for v in values.values())}/{len(results)} fields found"})
    from ..ai.summary import build_summary
    return {
        "case_id": "tonbo", "issuer": str(values.get("issuer_name") or "Unknown issuer").title(),
        "issue_type": "Mainboard IPO (Offer for Sale)", "stage": "Post-anchor",
        "documents": [d.meta() for d in docs.values()] + ([_policy_doc_meta(policy_index)] if policy_index else []),
        "fields": [to_record(r, docs) for r in results],
        "values": values,
        "exceptions": _extraction_exceptions(results, docs, errors),
        "audit": audit,
        "executive_summary": build_summary(docs, use_ai=use_ai),   # PUBLIC-only docs
        "data_root": data_root,
    }


def base_from_case(case: dict) -> dict:
    """Rebuild a base from a stored case JSON (demo mode), so edits and what-if recalculate there too."""
    values = {}
    for f in case["fields"]:
        v = f["value"]
        values[f["field_id"]] = (None if v is None else v if f["unit"] in ("TEXT", "DATE") else Decimal(v))
    return {**{k: case[k] for k in ("case_id", "issuer", "issue_type", "stage", "documents", "fields", "audit")},
            "values": values, "exceptions": [e for e in case["exceptions"] if e["kind"] in EXTRACTION_KINDS],
            "executive_summary": case.get("executive_summary"), "data_root": None}


def derive(base: dict, application_cr: Decimal | None, oversubscription: Decimal | None, internal: dict | None = None,
           policy_index: dict | None = None, overrides: dict | None = None, excluded: set | None = None,
           reconcile_refs: bool = False) -> dict:
    """Pure: values (+ reviewer overrides, minus rejected values) and the proposal -> metrics, checks, note."""
    values = dict(base["values"])
    values.update(overrides or {})
    for fid in excluded or ():
        values[fid] = None                       # a rejected value must not feed any calculation
    calc = compute(values)
    apply_proposal(calc, application_cr, oversubscription)
    compliance = evaluate(calc, internal, policy_index)
    recon = None
    if reconcile_refs and base.get("data_root"):   # local only: reference files are confidential
        from ..reconcile.reconcile import reconcile
        try:   # auxiliary check: a failure here must never block the case
            recon = reconcile(base["data_root"], {**values, **{k: mm.value for k, mm in calc.metrics.items()}})
        except Exception as e:
            recon = {"files": [], "items": [], "defects": [], "summary": {}, "error": f"{type(e).__name__}: {e}"[:200]}
    exceptions = [dict(e) for e in base["exceptions"]] + _derived_exceptions(calc, compliance, policy_index, recon)
    for i, e in enumerate(exceptions, 1):
        e["exception_id"] = f"x{i}"
    statuses = {c["status"] for c in compliance}
    overall = "FAIL" if "FAIL" in statuses else "MANUAL_REVIEW" if "MANUAL_REVIEW" in statuses else (
        "CONDITIONAL" if "CONDITIONAL" in statuses else "PASS")
    return {
        **{k: base[k] for k in ("case_id", "issuer", "issue_type", "stage", "documents")},
        "overall_status": overall, "open_exceptions": len(exceptions), "updated_at": _now(),
        "proposal": {"application_cr": None if application_cr is None else str(application_cr),
                     "oversubscription": None if oversubscription is None else str(oversubscription),
                     "note": "Reviewer inputs"},
        "fields": [dict(f) for f in base["fields"]],
        "metrics": [_metric_record(m) for m in calc.metrics.values()],
        "compliance": compliance, "exceptions": exceptions,
        "ic_note": _ic_note(values, {k: v.value for k, v in calc.metrics.items()}),
        "audit": list(base["audit"]),
        "reconciliation": recon,
        "executive_summary": base.get("executive_summary"),
    }


def build_case(data_root: Path, application_cr: Decimal | None = None, oversubscription: Decimal | None = None,
               internal: dict | None = None, include_classes=("PUBLIC",), policy_index: dict | None = None,
               reconcile_refs: bool = False, docs: dict | None = None, use_ai: bool | None = None) -> dict:
    base = extract_base(data_root, include_classes, docs, use_ai, policy_index)
    return derive(base, application_cr, oversubscription, internal, policy_index, reconcile_refs=reconcile_refs)


def load_internal(path: Path) -> dict | None:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
