"""OfferLedger API.

If the UC2 data package is present in data/uc2 (local only, git-ignored), cases are built by the real
pipeline. Otherwise the committed mock in contracts/mock is served, so the front-end always works.
"""
import json
import os
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[2]
MOCK_DIR = ROOT / "contracts" / "mock"
DATA_DIR = Path(os.environ.get("OFFERLEDGER_DATA", ROOT / "data" / "uc2"))
INTERNAL_INPUTS = ROOT / "data" / "internal_inputs.json"
POLICY_INDEX = ROOT / "data" / "policy_index.json"   # built locally by scripts/index_policy.py
USE_PIPELINE = os.environ.get("OFFERLEDGER_MODE", "auto") != "mock" and DATA_DIR.exists()

app = FastAPI(title="OfferLedger API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory store, loaded from mock files at startup.
CASES: dict[str, dict] = {}


PROPOSAL = {"application_cr": Decimal("595"), "oversubscription": Decimal("25")}  # demo reviewer inputs


def _build() -> dict:
    from .pipeline.case import build_case, load_internal
    from .policy.clauses import load_index
    return build_case(DATA_DIR, PROPOSAL["application_cr"], PROPOSAL["oversubscription"],
                      internal=load_internal(INTERNAL_INPUTS), policy_index=load_index(POLICY_INDEX),
                      reconcile_refs=True)


def _load() -> None:
    CASES.clear()
    if USE_PIPELINE:
        case = _build()
    else:
        case = json.loads((MOCK_DIR / "case_tonbo.json").read_text(encoding="utf-8"))
        case.pop("_note", None)
    CASES[case["case_id"]] = case


_load()

SUMMARY_KEYS = ["case_id", "issuer", "issue_type", "stage", "overall_status", "open_exceptions", "updated_at"]
SECTIONS = {"documents", "fields", "metrics", "compliance", "exceptions", "ic_note", "audit"}


class ReviewAction(BaseModel):
    action: Literal["ACCEPT", "EDIT", "REJECT"]
    reviewer: str
    value: Optional[str] = None
    comment: Optional[str] = None


def _case(case_id: str) -> dict:
    if case_id not in CASES:
        raise HTTPException(404, f"case {case_id} not found")
    return CASES[case_id]


def _find(items: list[dict], key: str, item_id: str) -> dict:
    for item in items:
        if item[key] == item_id:
            return item
    raise HTTPException(404, f"{item_id} not found")


def _review(case: dict, item: dict, target: str, body: ReviewAction, has_value: bool) -> dict:
    before = item.get("value") if has_value else item.get("status")
    if body.action == "EDIT":
        if not has_value or body.value is None:
            raise HTTPException(422, "EDIT needs a value and is only allowed on fields")
        if not body.comment:
            raise HTTPException(422, "EDIT needs a comment explaining the change")
        item["value"] = body.value
        item["review"] = "EDITED"
    else:
        item["review"] = "ACCEPTED" if body.action == "ACCEPT" else "REJECTED"
    item["reviewer"] = body.reviewer
    if body.comment:
        item["comment"] = body.comment
    case["audit"].append({
        "event_id": f"a{len(case['audit']) + 1}",
        "ts": datetime.now(timezone.utc).isoformat(),
        "actor": body.reviewer,
        "action": body.action,
        "target": target,
        "before": before,
        "after": item.get("value") if has_value else item.get("status"),
        "note": body.comment,
    })
    return item


class Proposal(BaseModel):
    application_cr: str
    oversubscription: str
    reviewer: str


@app.get("/api/health")
def health():
    return {"ok": True, "mode": "pipeline" if USE_PIPELINE else "mock"}


@app.post("/api/cases/{case_id}/proposal")
def set_proposal(case_id: str, body: Proposal):
    """Reviewer changes the bid amount / expected oversubscription; checks are recomputed and audited."""
    old = _case(case_id)
    if not USE_PIPELINE:
        raise HTTPException(409, "proposal recalculation needs the local data package (mock mode)")
    try:
        app_cr, over = Decimal(body.application_cr), Decimal(body.oversubscription)
    except InvalidOperation:
        raise HTTPException(422, "application_cr and oversubscription must be numbers")
    if app_cr <= 0 or over <= 0:
        raise HTTPException(422, "values must be positive")
    before = f"{PROPOSAL['application_cr']} Cr @ {PROPOSAL['oversubscription']}x"
    PROPOSAL.update(application_cr=app_cr, oversubscription=over)
    case = _build()
    case["audit"] = old["audit"] + [{
        "event_id": f"a{len(old['audit']) + 1}", "ts": datetime.now(timezone.utc).isoformat(),
        "actor": body.reviewer, "action": "SET_PROPOSAL", "target": case_id,
        "before": before, "after": f"{app_cr} Cr @ {over}x"}]
    CASES[case_id] = case
    return {k: case[k] for k in ("overall_status", "compliance")}


@app.get("/api/cases")
def list_cases():
    return [{k: c[k] for k in SUMMARY_KEYS} for c in CASES.values()]


@app.get("/api/cases/{case_id}")
def get_case(case_id: str):
    return _case(case_id)


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _export(case_id: str, kind: str, build, media: str, suffix: str) -> Response:
    case = _case(case_id)
    case["audit"].append({"event_id": f"a{len(case['audit']) + 1}", "ts": datetime.now(timezone.utc).isoformat(),
                          "actor": "system", "action": "EXPORT", "target": kind,
                          "note": f"overall {case['overall_status']}, {case['open_exceptions']} open exceptions"})
    name = f"{case['issuer'].replace(' ', '_')}_{suffix}"
    return Response(build(case), media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/cases/{case_id}/export/working.xlsx")
def export_working(case_id: str):
    from .export.excel import build_working
    return _export(case_id, "ipo_working", build_working, XLSX, "IPO_Working.xlsx")


@app.get("/api/cases/{case_id}/export/ic-note.docx")
def export_ic_note(case_id: str):
    from .export.word import build_ic_note
    return _export(case_id, "ic_note", build_ic_note, DOCX, "IC_Note_DRAFT.docx")


@app.get("/api/cases/{case_id}/export/ic-pack.zip")
def export_pack(case_id: str):
    """Everything an IC submission needs, with a SHA-256 manifest so the pack can be verified later."""
    import csv
    import hashlib
    import io
    import zipfile
    from .export.excel import build_working
    from .export.word import build_ic_note
    case = _case(case_id)

    def table(rows, cols):
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            row = {}
            for k in cols:
                v = r.get(k)
                row[k] = ", ".join(map(str, v)) if isinstance(v, list) else v
            w.writerow(row)
        return buf.getvalue().encode("utf-8-sig")

    files = {
        "IPO_Working.xlsx": build_working(case),
        "IC_Note_DRAFT.docx": build_ic_note(case),
        "exception_report.csv": table(case["exceptions"], ["exception_id", "severity", "kind", "message", "related", "resolved"]),
        "compliance_tests.csv": table(case["compliance"], ["test_id", "rule", "threshold", "actual", "status", "explanation", "policy_ref", "review"]),
        "audit_trail.csv": table(case["audit"], ["event_id", "ts", "actor", "action", "target", "before", "after", "note"]),
        "extracted_fields.csv": table([{**f, "source": f"{f['citations'][0]['doc_id']} p.{f['citations'][0]['page']}" if f["citations"] else ""}
                                       for f in case["fields"]], ["field_id", "label", "period", "value", "unit", "source", "confidence", "conflict", "review"]),
    }
    if case.get("reconciliation"):
        files["reconciliation.csv"] = table(case["reconciliation"]["items"], ["source", "item", "ours", "theirs", "verdict", "explanation"])
    ev = ROOT / "outputs" / "Evaluation_Report.md"
    if ev.exists():
        files["Evaluation_Report.md"] = ev.read_bytes()
    manifest = {"case_id": case_id, "issuer": case["issuer"], "overall_status": case["overall_status"],
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "sources": [{"name": d["name"], "sha256": d.get("sha256")} for d in case["documents"]],
                "files": {n: hashlib.sha256(b).hexdigest() for n, b in files.items()}}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items():
            z.writestr(n, b)
        z.writestr("manifest.json", json.dumps(manifest, indent=1, ensure_ascii=False))
    case["audit"].append({"event_id": f"a{len(case['audit']) + 1}", "ts": datetime.now(timezone.utc).isoformat(),
                          "actor": "system", "action": "EXPORT", "target": "ic_pack", "note": f"{len(files)} files + manifest"})
    name = f"{case['issuer'].replace(' ', '_')}_IC_Pack.zip"
    return Response(buf.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.post("/api/lab/run")
def run_robustness_lab():
    if not USE_PIPELINE:
        raise HTTPException(409, "the robustness lab needs the local data package")
    from .lab.robustness import run_lab
    return run_lab(DATA_DIR)


@app.get("/api/evaluation")
def get_evaluation():
    path = ROOT / "outputs" / "evaluation.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    pub = ROOT / "contracts" / "mock" / "evaluation.json"
    if pub.exists():
        return json.loads(pub.read_text(encoding="utf-8"))
    raise HTTPException(404, "no evaluation yet: run python -m scripts.evaluate")


_DOCS: dict = {}


def _documents() -> dict:
    if not _DOCS and USE_PIPELINE:
        from .pipeline.ingest import ingest_folder
        _DOCS.update(ingest_folder(DATA_DIR))
    return _DOCS


@app.get("/api/documents/{doc_id}/pages/{page}.png")
def page_image(doc_id: str, page: int, q: Optional[str] = None, box: Optional[str] = None, dpi: int = 110):
    """Render a source page with the cited text highlighted (q = text to find, box = x0,y0,x1,y1 in PDF points).

    Pipeline mode only: in mock mode the PDFs are not present, so the UI shows the cited snippet instead.
    """
    import pymupdf
    doc = _documents().get(doc_id)
    if doc is None:
        raise HTTPException(404, "document not available (mock mode or unknown id)")
    if not 1 <= page <= doc.page_count:
        raise HTTPException(404, "page out of range")
    dpi = max(60, min(dpi, 200))
    with pymupdf.open(doc.path) as pdf:
        pg = pdf[page - 1]
        rects = []
        if q:
            for needle in {q.strip(), q.strip().replace(",", "")}:
                if needle:
                    rects += pg.search_for(needle[:120])
        if box:
            try:
                x0, y0, x1, y1 = (float(v) for v in box.split(","))
                rects.append(pymupdf.Rect(x0, y0, x1, y1))
            except ValueError:
                raise HTTPException(422, "box must be x0,y0,x1,y1")
        for r in rects:
            pg.draw_rect(r + (-2, -2, 2, 2), color=(0.96, 0.62, 0.04), fill=(1, 0.82, 0.2), fill_opacity=0.35, width=1.5)
        png = pg.get_pixmap(dpi=dpi).tobytes("png")
    return Response(png, media_type="image/png", headers={"X-Highlights": str(len(rects)), "Cache-Control": "no-store"})


@app.get("/api/cases/{case_id}/{section}")
def get_section(case_id: str, section: str):
    key = "ic_note" if section == "ic-note" else section
    if key not in SECTIONS:
        raise HTTPException(404, f"unknown section {section}")
    return _case(case_id)[key]


@app.post("/api/cases/{case_id}/fields/{field_id}/review")
def review_field(case_id: str, field_id: str, body: ReviewAction):
    case = _case(case_id)
    return _review(case, _find(case["fields"], "field_id", field_id), field_id, body, has_value=True)


@app.post("/api/cases/{case_id}/compliance/{test_id}/review")
def review_test(case_id: str, test_id: str, body: ReviewAction):
    case = _case(case_id)
    return _review(case, _find(case["compliance"], "test_id", test_id), test_id, body, has_value=False)


# Serve the built workbench (frontend/dist) from the same origin in production. Mounted last so /api wins.
_DIST = ROOT / "frontend" / "dist"
if _DIST.exists():
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="workbench")
