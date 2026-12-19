# OfferLedger

Auditable IPO Note & Policy Compliance Workbench for AU Bank DCM
(AUreka Hackathon, UC2: AI-Powered IPO Note and Investment Working Automation).

**AI reads, Python calculates, a human decides.**

## What it does

- **Reads the offer documents** (RHP, NSE filings, anchor letter, rating rationale; scanned pages via local OCR) and extracts
  56 values, each with the document, page and exact source text. Where sources overlap it cross-checks them and raises a
  conflict instead of choosing silently.
- **Calculates in exact decimals** (38 metrics: issue size, market cap, P/E, margins, ROE, allotment, holding), each with
  its formula and inputs, so any number can be traced to its source pages.
- **Checks the Investment Policy and limits**, with the clause located in the scanned policy by local OCR. Missing or
  uncertain inputs block a conclusion (MANUAL_REVIEW); prior-note inputs are CONDITIONAL until Treasury confirms.
- **Writes the outputs**: IPO Working (.xlsx, live formulas checked against the engine), draft IC Note (.docx, every figure
  cited), and a one-click IC pack with a SHA-256 manifest.
- **Proves itself**: reconciliation against the bank's validated working (it found 4 defects in the sample), a 12-scenario
  robustness lab, and a self-evaluation against every judging criterion ([docs/EVALUATION.md](docs/EVALUATION.md)).
- **Reviewer workbench**: evidence viewer (click any value, see the highlighted source page), lineage trees, what-if bid
  sliders, accept/edit/reject with mandatory reasons, full audit trail. The system never writes the recommendation.

## Quick start

```bash
docker compose up --build        # http://localhost:8000 (demo data; mount ./data for the real pipeline)
```
or on Windows for development: `./run.ps1` (API on :8000, workbench on :5173).

## Docs

- [Technical Note](docs/TECHNICAL_NOTE.md): architecture, controls, declared models/libraries, how to run
- [Evaluation Report](docs/EVALUATION.md): results against each judging criterion, robustness lab, latency
- [Design choices](docs/DESIGN.md): ideas considered, scored against the judging weights
- [API contract](contracts/api.md)

## Repo layout

| Folder | Owner | What |
|---|---|---|
| `backend/` | Siddardha | FastAPI: PDF parsing, OCR, cited extraction, Decimal calculations, policy engine, Excel/Word export, audit log |
| `frontend/` | Isha (review), Siddardha | React + TypeScript + Vite + Tailwind workbench |
| `contracts/` | both | API contract (`api.md`) and shared mock data (`mock/`). Change it together. |
| `data/` | local only | UC2 data package. Git-ignored. |

## Run the backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows  (source .venv/bin/activate on Mac/Linux)
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs

If the UC2 package is unzipped into `data/uc2/` (local only), the API runs the real pipeline:
ingest PDFs → cited extraction (regex over ranked sources, no AI for numbers) → Decimal calculations →
JSON policy rules → case JSON. Without it, the API serves `contracts/mock/` (same shape, real public values).

Tests: `python -m pytest -q` (pipeline tests skip automatically if `data/uc2` is absent).

## Pipeline (backend/app)

| Module | Does |
|---|---|
| `pipeline/ingest.py` | PDF → pages, scanned-page detection, SHA-256, classification from folder, source rank |
| `pipeline/extract.py` | Field specs → candidates with page + snippet; highest rank wins; disagreement = conflict |
| `pipeline/numbers.py` | Indian number parsing (`36,48,013`, `(177.37)`, `Nil`), ₹ million → ₹ crore |
| `pipeline/calc.py` | Decimal metrics with formula + inputs; missing input / zero denominator → exception |
| `policy/rules.json` + `policy/engine.py` | Rules as data; missing inputs block a conclusion (MANUAL_REVIEW) |
| `pipeline/case.py` | Builds the full case: fields, metrics, compliance, exceptions, IC note sections, audit |

Internal inputs (bank limits, current exposure) go in `data/internal_inputs.json` (git-ignored), never in the repo.

### Policy (scanned, RESTRICTED): local OCR

```bash
cd backend
python -m scripts.index_policy     # ~3 min first run, cached in data/ocr_cache afterwards
```

OCR runs on this machine (RapidOCR/ONNX, no network). It writes `data/policy_index.json` (git-ignored) and prints
metadata only. Each rule gets `LOCATED` (page + line range), `AMBIGUOUS` (several pages) or `NOT_FOUND`.
`NOT_FOUND` blocks the check (MANUAL_REVIEW), per the package rule that uncertain policy inputs block a conclusion.
OCR accuracy, measured on RHP pages that have a text layer: 95–97% characters, 104/104 numbers.

## Rule sources

Every policy rule in `backend/app/policy/rules.json` states its `basis`. The UC2 Problem Statement (section 7, stage 5) gives rating,
market cap, profitability, 10% free float, holding below 1%, the ₹50 Cr industry/group concentration cap and the 5% stop-loss.
The bank's sample IC note gives the separate ₹50 Cr per-issue allotment cap, the RBI defaulter screen and the exposure limits.
A rule whose threshold or input cannot be confirmed stays in MANUAL_REVIEW.

## Demo mode and live mode

Without `data/uc2`, the app serves public demo data for Tonbo: "Run live" in the Robustness lab and the reconciliation are off.
For live mode: unzip the UC2 package into `data/uc2`, run `python -m scripts.index_policy` and
`python -m scripts.build_internal_inputs` in `backend/`, then restart. The header badge changes to "live pipeline".

## Timing a real review

The cockpit's "Human review, timed" row measures the reviewer's own time: from the first review action to the last export after it.
It is also recorded in the IC pack manifest. One analyst-run review gives the measured figure for the productivity criterion.

## Public demo (Render)

`render.yaml` deploys the Docker image in demo mode: Render dashboard → New → Blueprint → this repository. It serves public data only.
Visitors share one case, so "Reset demo" discards all edits, and the case also resets after 30 idle minutes.
Free instances sleep when idle: open the link a minute or two before showing it.

## Data rule

`contracts/mock/` is generated from the PUBLIC Tonbo documents only. Do not commit real UC2 files, and do not paste RESTRICTED
documents into any AI tool. Promoters' home addresses and birth details are removed before any output is written.
