# OfferLedger

Auditable IPO Note & Policy Compliance Workbench for AU Bank DCM
(AUreka Hackathon, UC2: AI-Powered IPO Note and Investment Working Automation).

**AI reads, Python calculates, a human decides.**

## Docs

- [Technical Note](docs/TECHNICAL_NOTE.md): architecture, controls, declared models/libraries, how to run
- [Evaluation Report](docs/EVALUATION.md): results against each judging criterion, robustness lab, latency
- [Design choices](docs/DESIGN.md): ideas considered, scored against the judging weights
- [API contract](contracts/api.md)

## Repo layout

| Folder | Owner | What |
|---|---|---|
| `backend/` | Siddardha | FastAPI: PDF parsing, OCR, cited extraction, Decimal calculations, policy engine, Excel/Word export, audit log |
| `frontend/` | Isha | React + TypeScript + Vite + Tailwind workbench |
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

## Front-end (Isha)

Scaffold inside `frontend/` (e.g. `npm create vite@latest . -- --template react-ts`),
then either call `http://localhost:8000/api/...` or import the JSON in `contracts/mock/` directly.

## Timeline (prototype phase, ends Dec 20 11:59 PM IST)

- Dec 13–14: setup, API contract, PDF parsing + OCR
- Dec 15–16: cited extraction, calculation engine, 7 policy checks
- Dec 17: IPO Working (Excel) + IC Note (Word), audit trail
- Dec 18: connect front-end to real API, Tonbo end-to-end run
- Dec 19–20: timed benchmark, demo video, README, submit

## Data rule

The mock data is **synthetic**. Do not commit real UC2 files, and do not paste RESTRICTED
documents into any AI tool.
