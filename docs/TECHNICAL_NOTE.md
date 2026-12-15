# OfferLedger: Technical Note

Auditable IPO Note & Policy Compliance Workbench for AU Bank DCM (AUreka 2026, UC2).
**AI reads, Python calculates, a human decides.**

## 1. Architecture

```
 PDFs / DOCX / PPTX (data/uc2, local)                    Reviewer (browser)
        │                                                        ▲
        ▼                                                        │ React workbench (frontend/)
 ┌──────────────┐  page text, SHA-256,   ┌──────────────┐  JSON  │ evidence viewer · lineage · what-if
 │  Ingestion   │──scanned-page flags──▶│  Extraction  │────────┤ compliance · exceptions · audit
 │ PyMuPDF      │                       │ ranked regex │        │
 │ RapidOCR     │◀── OCR for scans ─────│ + citations  │        │ FastAPI (backend/app/main.py)
 └──────────────┘                       └──────┬───────┘        │
                                               ▼                │
 ┌──────────────┐ JSON rules + local   ┌──────────────┐         │
 │ Policy engine│◀─policy evidence ────│ Calculation  │         │
 │ PASS/FAIL/   │  (OCR, page+lines)   │ Decimal only │         │
 │ CONDITIONAL/ │                      │ formula+inputs│        │
 │ MANUAL_REVIEW│                      └──────┬───────┘         │
 └──────┬───────┘                             ▼                 │
        ▼                      ┌──────────────────────────────┐ │
 Exceptions, reconciliation ──▶│ Case JSON (contracts/api.md) │─┘
 vs validated working/note     └──────────────┬───────────────┘
                                              ▼
              IPO Working (.xlsx, live formulas + parity) · IC Note (.docx, cited) · IC Pack (.zip + SHA-256 manifest)
```

| Module | Responsibility |
|---|---|
| `pipeline/ingest.py` | PDF → pages; scanned-page detection; SHA-256; classification from package folder; source rank |
| `pipeline/ocr.py` | Local RapidOCR (ONNX) for scanned pages; row clustering keeps table columns in order; cache in `data/` |
| `pipeline/extract.py` | 56 field specs; every match is a candidate with page + snippet; highest-authority source wins; disagreement → conflict |
| `pipeline/calc.py` | 38 metrics in `Decimal`; each records formula and inputs; missing input / zero or negative denominator → exception |
| `policy/` | Rules as JSON; policy evidence located by OCR line windows; uncertain inputs block a conclusion |
| `reconcile/` | Compares engine values with the bank's validated working and prior note; detects defects in those references |
| `lab/robustness.py` | 12 adversarial scenarios from the data document, run as mutations of the real documents |
| `ai/summary.py` | Executive summary from PUBLIC RHP pages; number guard rejects unsupported sentences |
| `export/` | Excel IPO Working (live formulas + engine parity), Word IC Note (cited), IC Pack zip |

## 2. Controls

| Risk | Control |
|---|---|
| Wrong number in the note | Numbers come only from cited extraction + Decimal calculation; Excel formulas checked against the engine (21/21) |
| Silent choice between sources | Source hierarchy + field-level authority; any disagreement is a `SOURCE_CONFLICT` exception |
| Wrong units | Unit must be detected in the table header (₹ million → ₹ crore); unexpected unit → field missing, never guessed |
| Rounding drift | Values unrounded end to end; rounding at display only |
| Uncertain policy input | Threshold not located in the policy extract, or missing limit input → `MANUAL_REVIEW`; prior-note inputs → `CONDITIONAL` |
| Personal data | Home addresses, birth details and personal ID numbers are removed from RHP text before extraction, AI drafting or export |
| Wrong policy section | SME criteria are never evidence for a mainboard issue; a rule whose threshold is not located blocks and points to the related passage |
| AI hallucination | AI never produces numbers used in calculations; narrative sentences must cite a provided page and every number must appear on it |
| Confidential data leakage | RESTRICTED/CONFIDENTIAL files are read only on the local machine; their text, figures and policy locations are git-ignored (`data/`) and never sent to a model; the public mock is built from PUBLIC documents only and leak-checked |
| Tampering / version doubt | SHA-256 of every source in the case, the Excel Sources sheet, the Word annexure and the IC Pack manifest |
| Unreviewed changes | Every review action, proposal change and export is an audit event (actor, time, before/after, reason); edits require a comment |
| Final decision | The system never writes the recommendation; approvals are blank sign-off blocks |
| Reviewer edits ignored by maths | The case is always *derived* from extraction + reviewer state: an edit recalculates every metric and check; a rejected value is excluded from all calculations (Excel shows `REJECTED`, the note shows —) |
| Lost work / corrupted state | Reviewer state (edits, rejections, reviews, audit) survives every recalculation; changes run under a lock and are rolled back if recalculation fails; new state is built fully before it is swapped in |
| Bad input | Proposal must be finite, 0 < bid ≤ ₹1,00,000 Cr, 1–1,000× oversubscription; numeric edits must be finite numbers; reviewer IDs and comments are length- and character-checked |
| Injection from documents | Text from PDFs is escaped in the UI (no HTML execution), never written as an Excel formula, CSV cells starting with = + - @ are neutralised, XML-illegal characters stripped before Office export |
| Silent zeros in Excel | Missing or rejected inputs are written as text, so dependent formulas show "input missing" instead of a computed 0; parity reports "blocked" rather than a false match |
| Wrong highlight | Short values that repeat on a page are located through the cited phrase; verified 74/74 citations land on the cited occurrence (21 of them ambiguous by value alone) |
| Unreadable file | A corrupt PDF is skipped and reported as an `INGEST_ERROR`; a broken local file at start-up falls back to demo data and `/api/health` says why |

## 3. External models, APIs, libraries and data (declared per the package Read Me)

| Item | Use | Data it sees |
|---|---|---|
| Claude `claude-opus-5-5` (Anthropic API), optional | Executive-summary drafting with structured output and refusal fallback | PUBLIC RHP pages only |
| RapidOCR + ONNX Runtime | Local OCR of scanned pages | Local only |
| PyMuPDF, pdfplumber | PDF text and rendering | Local only |
| openpyxl, python-docx, python-pptx | Reading/writing Office files | Local only |
| FastAPI, Pydantic, Uvicorn | API | Local only |
| React, TypeScript, Vite, Tailwind | Reviewer workbench | Case JSON from the local API |
| Development tools | Claude Code (Anthropic) and Google Antigravity were used to write code | Public documents and code only |

No third-party datasets are used. Public-market snapshots are limited to the files supplied in the package.

## 4. Running it

```bash
# backend
cd backend
python -m venv .venv && .venv\Scripts\activate      # source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
# place the UC2 package in data/uc2 (git-ignored), then once:
python -m scripts.index_policy            # local OCR of the scanned policy (~3 min, cached)
python -m scripts.build_internal_inputs   # local limits file from the CME slide + prior note
python -m scripts.evaluate                # evaluation report + robustness lab
uvicorn app.main:app --port 8000

# frontend
cd frontend && npm install && npm run dev   # http://localhost:5173
```

Without `data/uc2` the API serves `contracts/mock/` (real public Tonbo values), so the UI and tests run anywhere.
Optional AI drafting: `ant auth login` (or set `ANTHROPIC_API_KEY`); without credentials the summary is extractive.

## 5. Limitations and next steps

See `docs/EVALUATION.md`. Next: maker-checker roles with SSO, more held-out IPO cases for the benchmark, a peer-comparison
module from approved market snapshots, and Treasury feed integration for live exposure.
