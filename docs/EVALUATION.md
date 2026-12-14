# OfferLedger: Evaluation Report (Tonbo Imaging development case)

_Generated 2026-12-14 19:51 UTC by `scripts/evaluate.py`. Counts and rates only; no confidential values._

| Criterion (weight) | Result | Target |
|---|---|---|
| Extraction accuracy (20%) | 23/24 fields agree with the bank's validated working/note (95.8%); 56/56 fields found; differs on: Net worth used for price-to-book (reference basis not stated; flagged for reviewer) | ≥95% |
| Numerical accuracy (20%) | 18/18 computed values agree with the reference on the same basis; 2 method differences explained (P/E at upper band, P/E at lower band: template annualises PAT ÷ shares, RHP reports diluted EPS); 21/21 formulas match the Decimal engine after Excel recalculation, 0 error cells (reproduce: scripts/verify_excel.ps1) | 100% |
| Source traceability (15%) | 100.0% of values cite document + page; 100.0% of metrics expose formula + inputs; policy evidence: 4 located, 3 ambiguous, 3 not in extract | 100% |
| Policy compliance (15%) | 7/10 checks concluded, 3 blocked for reviewer by design; {'PASS': 4, 'FAIL': 0, 'CONDITIONAL': 3, 'MANUAL_REVIEW': 3} | rule-correct |
| Output completeness (10%) | IC note sections 10/10 (100.0%); summary mode: extractive | ≥90% |
| Productivity (10%) | machine time end to end 2.05 s vs 4–6 analyst hours per IPO note (assumption; to be confirmed with DCM) → >99.9% time reduction (reviewer validation time not included) | ≥60% |
| Usability & auditability (10%) | evidence viewer, lineage, what-if, audit trail of every action, SHA-256 per source | — |

## Robustness lab: 12/12 adversarial scenarios handled

| Scenario | Result |
|---|---|
| conflict_price_band | ✅ |
| amended_anchor_price | ✅ |
| ofs_conflict | ✅ |
| missing_pl_page | ✅ |
| scanned_pl_page | ✅ |
| unit_trap | ✅ |
| rating_downgrade | ✅ |
| negative_outlook | ✅ |
| loss_year | ✅ |
| zero_eps | ✅ |
| oversized_bid | ✅ |
| anchor_letter_missing | ✅ |

## OCR accuracy (local RapidOCR, measured on RHP pages that have a text layer)

Character similarity 0.950–0.974, numbers recovered 104/104.

## Latency by stage (seconds)

| Stage | s |
|---|---|
| ingest (8 PDFs, 609 pages) | 1.28 |
| extract + calculate + policy + reconcile + summary | 0.56 |
| generate Excel + Word | 0.21 |

## Known limitations

- One development case (Tonbo). Accuracy is measured against the bank's sample working/note, which itself contains defects; truncation differences are counted as agreement at the reference's precision.
- Three policy thresholds (free float, ₹50 Cr maximum allotment, RBI defaulter list) are not present in the supplied policy extract; those checks are blocked for reviewer confirmation.
- The CME slide is redacted: limit bases and current exposure come from the prior note (rank 6) and are marked CONDITIONAL until Treasury confirms.
- Manual baseline time is an assumption until timed with the DCM team.
- Narrative sections are extractive unless Claude credentials are configured; AI text is number-guarded.
