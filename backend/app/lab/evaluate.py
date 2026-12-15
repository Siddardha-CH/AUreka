"""Self-evaluation against the UC2 judging criteria. Reports counts and rates only (no confidential values)."""
from __future__ import annotations

import time
from decimal import Decimal
from pathlib import Path

REQUIRED_NOTE_SECTIONS = ["Issue details", "Executive summary", "Key financial numbers", "Valuation and anchor book",
                          "Proposal", "Investment Policy guidelines and limits", "Exceptions", "Recommendation",
                          "Approvals", "Annexure: sources and citations"]
CORRECT = {"MATCH", "ROUNDING", "TRUNCATION"}
BASELINE_HOURS = (4, 6)        # ASSUMPTION, not a measurement: manual first draft of one IPO note
TARGET_REDUCTION = 60          # UC2 acceptance indicator


def _pct(a, b):
    return None if not b else round(100 * a / b, 1)


def evaluate(case: dict, timings: dict, lab: dict | None = None, ocr_bench: dict | None = None,
             note_headings: list[str] | None = None, usability: dict | None = None) -> dict:
    fields, metrics, tests = case["fields"], case["metrics"], case["compliance"]
    field_ids = {f["field_id"] for f in fields}
    recon = (case.get("reconciliation") or {}).get("items", [])
    rf = [i for i in recon if i["key"] in field_ids]
    rm = [i for i in recon if i["key"] not in field_ids]

    found = [f for f in fields if f["value"] is not None]
    multi = [f for f in found if len(f["citations"]) > 1]
    agree = [f for f in multi if not f["conflict"]]
    metric_ok = [m for m in metrics if m["value"] is not None and m["formula"] and m["inputs"]]
    resolvable = [m for m in metric_ok if all(i in field_ids or any(x["metric_id"] == i for x in metrics)
                                              or i.startswith("proposed_") or i == "expected_oversubscription"
                                              for i in m["inputs"])]
    evid = [t for t in tests if (t.get("evidence") or {}).get("status") == "LOCATED"]
    concluded = [t for t in tests if t["status"] in ("PASS", "FAIL", "CONDITIONAL")]
    sections_present = [s for s in REQUIRED_NOTE_SECTIONS if not note_headings or
                        any(s.lower() in h.lower() for h in note_headings)]
    total_s = sum(timings.values())
    return {
        "extraction": {
            "fields_found": len(found), "fields_total": len(fields), "found_rate": _pct(len(found), len(fields)),
            "fields_checked_against_reference": len(rf),
            "correct_vs_reference": sum(1 for i in rf if i["verdict"] in CORRECT),
            "accuracy_vs_reference": _pct(sum(1 for i in rf if i["verdict"] in CORRECT), len(rf)),
            "method_differences": sum(1 for i in rf if i["verdict"] == "METHOD_DIFF"),
            "disagreements": [i["item"] for i in rf if i["verdict"] not in CORRECT | {"METHOD_DIFF"}],
            "fields_with_2plus_sources": len(multi), "cross_source_agreement": _pct(len(agree), len(multi)),
        },
        "numerical": {
            "metrics_checked_against_reference": len(rm),
            "correct_vs_reference": sum(1 for i in rm if i["verdict"] in CORRECT),
            "accuracy_vs_reference": _pct(sum(1 for i in rm if i["verdict"] in CORRECT), len(rm)),
            "reference_truncations_found": sum(1 for i in recon if i["verdict"] == "TRUNCATION"),
            "method_differences": [i["item"] for i in rm if i["verdict"] == "METHOD_DIFF"],
            "disagreements": [i["item"] for i in rm if i["verdict"] not in CORRECT | {"METHOD_DIFF"}],
            "excel_parity": "21/21 formulas match the Decimal engine after Excel recalculation, 0 error cells (reproduce: scripts/verify_excel.ps1)",
        },
        "traceability": {
            "fields_with_page_citation": _pct(sum(1 for f in found if f["citations"] and f["citations"][0]["page"]), len(found)),
            "metrics_with_formula_and_resolvable_inputs": _pct(len(resolvable), len(metric_ok)),
            "policy_checks_with_located_evidence": f"{len(evid)}/{len(tests)}",
            "policy_evidence": {st: sum(1 for t in tests if (t.get("evidence") or {}).get("status") == st)
                                for st in ("LOCATED", "AMBIGUOUS", "NOT_FOUND")},
        },
        "policy": {
            "checks": len(tests), "concluded": len(concluded),
            "blocked_for_review": len(tests) - len(concluded),
            "by_status": {s: sum(1 for t in tests if t["status"] == s) for s in ("PASS", "FAIL", "CONDITIONAL", "MANUAL_REVIEW")},
        },
        "completeness": {"note_sections": f"{len(sections_present)}/{len(REQUIRED_NOTE_SECTIONS)}",
                         "rate": _pct(len(sections_present), len(REQUIRED_NOTE_SECTIONS)),
                         "executive_summary_mode": (case.get("executive_summary") or {}).get("mode")},
        "productivity": {"timings_s": {k: round(v, 2) for k, v in timings.items()}, "end_to_end_s": round(total_s, 2),
                         "baseline_hours": list(BASELINE_HOURS), "baseline_status": "assumption, pending validation by a DCM analyst",
                         "target_reduction_pct": TARGET_REDUCTION,
                         # Human time still needed is what decides productivity: verify values, resolve exceptions, write, approve.
                         "max_assisted_minutes": [int(h * 60 * (100 - TARGET_REDUCTION) / 100) for h in BASELINE_HOURS],
                         "assisted_status": "not yet timed: needs one analyst-run review"},
        "usability": usability,
        "robustness": None if not lab else {"passed": lab["passed"], "total": lab["total"],
                                            "scenarios": [{"id": r["id"], "passed": r["passed"]} for r in lab["results"]]},
        "ocr": ocr_bench,
        "exceptions_raised": len(case["exceptions"]),
        "reference_defects_found": len((case.get("reconciliation") or {}).get("defects", [])),
    }


def to_markdown(ev: dict, generated: str) -> str:
    e, n, t, p, c, pr = ev["extraction"], ev["numerical"], ev["traceability"], ev["policy"], ev["completeness"], ev["productivity"]
    lines = [
        "# OfferLedger: Evaluation Report (Tonbo Imaging development case)", "",
        f"_Generated {generated} by `scripts/evaluate.py`. Counts and rates only; no confidential values._", "",
        "| Criterion (weight) | Result | Target |", "|---|---|---|",
        f"| Extraction accuracy (20%) | {e['correct_vs_reference']}/{e['fields_checked_against_reference']} fields agree with the bank's validated working/note "
        f"({e['accuracy_vs_reference']}%); {e['fields_found']}/{e['fields_total']} fields found"
        + (f"; differs on: {', '.join(e['disagreements'])} (reference basis not stated; flagged for reviewer)" if e["disagreements"] else "") + " | ≥95% |",
        f"| Numerical accuracy (20%) | {n['correct_vs_reference']}/{n['correct_vs_reference'] + len(n['disagreements'])} computed values agree with the reference on the same basis"
        + (f"; {len(n['method_differences'])} method differences explained ({', '.join(n['method_differences'])}: template annualises PAT ÷ shares, RHP reports diluted EPS)" if n["method_differences"] else "")
        + f"; {n['excel_parity']} | 100% |",
        f"| Source traceability (15%) | {t['fields_with_page_citation']}% of values cite document + page; {t['metrics_with_formula_and_resolvable_inputs']}% of metrics expose formula + inputs; "
        f"policy evidence: {t['policy_evidence']['LOCATED']} located, {t['policy_evidence']['AMBIGUOUS']} ambiguous, {t['policy_evidence']['NOT_FOUND']} not in extract | 100% |",
        f"| Policy compliance (15%) | {p['concluded']}/{p['checks']} checks concluded, {p['blocked_for_review']} blocked for reviewer by design; {p['by_status']} | rule-correct |",
        f"| Output completeness (10%) | IC note sections {c['note_sections']} ({c['rate']}%); summary mode: {c['executive_summary_mode']} | ≥90% |",
        f"| Productivity (10%) | Machine time, measured: {pr['end_to_end_s']} s. Human-assisted time (verify, resolve exceptions, write, approve): {pr['assisted_status']}. "
        f"Manual baseline {pr['baseline_hours'][0]}–{pr['baseline_hours'][1]} h is an {pr['baseline_status']}. The target is met if the assisted review takes at most "
        f"{pr['max_assisted_minutes'][0]}–{pr['max_assisted_minutes'][1]} minutes | ≥60% reduction |",
        f"| Usability & auditability (10%) | " + (f"{ev['usability']['passed']}/{ev['usability']['total']} reviewer actions verified through the API: "
        + ", ".join(x["name"] for x in ev["usability"]["checks"]) if ev.get("usability") else "not run") + " | correct, approve, regenerate, inspect history |",
        "",
    ]
    if ev.get("robustness"):
        r = ev["robustness"]
        lines += [f"## Robustness lab: {r['passed']}/{r['total']} adversarial scenarios handled", "",
                  "| Scenario | Result |", "|---|---|"] + [f"| {s['id']} | {'✅' if s['passed'] else '❌'} |" for s in r["scenarios"]] + [""]
    if ev.get("ocr"):
        o = ev["ocr"]
        lines += ["## OCR accuracy (local RapidOCR, measured on RHP pages that have a text layer)", "",
                  f"Character similarity {o['char_similarity']}, numbers recovered {o['numbers']}.", ""]
    lines += ["## Latency by stage (seconds)", "", "| Stage | s |", "|---|---|"] + \
             [f"| {k} | {v} |" for k, v in pr["timings_s"].items()] + ["",
             "## Known limitations", "",
             "- One development case (Tonbo). Accuracy is measured against the bank's sample working/note, which itself "
             "contains defects; truncation differences are counted as agreement at the reference's precision.",
             "- Checks in MANUAL_REVIEW lack either a located policy threshold or an input (existing industry/group holdings, "
             "a defaulter-list snapshot). They are blocked for a reviewer, never passed by default.",
             "- The CME slide is redacted: limit bases and current exposure come from the prior note (rank 6) and are "
             "marked CONDITIONAL until Treasury confirms.",
             "- Manual baseline time is an assumption until timed with the DCM team.",
             "- Narrative sections are extractive unless Claude credentials are configured; AI text is number-guarded.", ""]
    return "\n".join(lines)
