# OfferLedger

Auditable IPO Note & Policy Compliance Workbench for AU Bank DCM
(AUreka Hackathon, UC2: AI-Powered IPO Note and Investment Working Automation).

**AI reads, Python calculates, a human decides.**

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

Right now every endpoint returns the mock data in `contracts/mock/`, so the front-end
can be built against the real URLs before the pipeline is finished.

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
