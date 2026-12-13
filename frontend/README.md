# frontend/ (Isha)

React + TypeScript + Vite + Tailwind.

Start: `npm create vite@latest . -- --template react-ts`, then add Tailwind.

- API contract: `../contracts/api.md`
- Mock data: `../contracts/mock/case_tonbo.json` (import directly until the backend is running)
- Backend: `http://localhost:8000/api` (CORS allows `localhost:5173`)

Screens to build (see deck slide 7):
1. Case list
2. Workbench: fields table + PDF evidence panel (click a value to see its citation)
3. Compliance checks (PASS / FAIL / CONDITIONAL / MANUAL_REVIEW) with accept/reject
4. Exceptions panel
5. IC Note preview
6. Audit trail
