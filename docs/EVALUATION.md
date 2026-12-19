# OfferLedger: Evaluation Report (Tonbo Imaging development case)

_Generated 2026-12-19 16:49 UTC by `scripts/evaluate.py`. Counts and rates only; no confidential values._

| Criterion (weight) | Result | Target |
|---|---|---|
| Extraction accuracy (20%) | 23/24 fields agree with the bank's validated working/note (95.8%); 56/56 fields found; differs on: Net worth used for price-to-book (reference basis not stated; flagged for reviewer) | ≥95% |
| Numerical accuracy (20%) | 18/18 computed values agree with the reference on the same basis; 2 method differences explained (P/E at upper band, P/E at lower band: template annualises PAT ÷ shares, RHP reports diluted EPS); 21/21 formulas match the Decimal engine after Excel recalculation, 0 error cells (reproduce: scripts/verify_excel.ps1) | 100% |
| Source traceability (15%) | 100.0% of values cite document + page; 100.0% of metrics expose formula + inputs; policy evidence: 5 located, 4 ambiguous, 3 not in extract | 100% |
| Policy compliance (15%) | 7/12 checks concluded, 5 blocked for reviewer by design; {'PASS': 4, 'FAIL': 0, 'CONDITIONAL': 3, 'MANUAL_REVIEW': 5} | rule-correct |
| Output completeness (10%) | IC note sections 10/10 (100.0%); summary mode: extractive | ≥90% |
| Productivity (10%) | Machine time, measured: 5.42 s. Human-assisted time (verify, resolve exceptions, write, approve): not yet timed: needs one analyst-run review. Manual baseline 4–6 h is an assumption, pending validation by a DCM analyst. The target is met if the assisted review takes at most 96–144 minutes | ≥60% reduction |
| Usability & auditability (10%) | 6/6 reviewer actions verified through the API: correct a value and recalculate, reason required for a correction, approve, reject, regenerate the IC note, inspect history with before/after, user, reason, time | correct, approve, regenerate, inspect history |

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
| ingest (8 PDFs, 609 pages) | 3.41 |
| extract + calculate + policy + reconcile + summary | 1.29 |
| generate Excel + Word | 0.73 |

## Known limitations

- One development case (Tonbo). Accuracy is measured against the bank's sample working/note, which itself contains defects; truncation differences are counted as agreement at the reference's precision.
- Checks in MANUAL_REVIEW lack either a located policy threshold or an input (existing industry/group holdings, a defaulter-list snapshot). They are blocked for a reviewer, never passed by default.
- The CME slide is redacted: limit bases and current exposure come from the prior note (rank 6) and are marked CONDITIONAL until Treasury confirms.
- Manual baseline time is an assumption until timed with the DCM team.
- Narrative sections are extractive unless Claude credentials are configured; AI text is number-guarded.
