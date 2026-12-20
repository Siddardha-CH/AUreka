"""OfferLedger API.

If the UC2 data package is present in data/uc2 (local only, git-ignored), cases are built by the real
pipeline. Otherwise the committed mock in contracts/mock is served, so the front-end always works.
"""
import json
import os
import threading
import time
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from pydantic import Field as PField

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

# ---------------------------------------------------------------- state
# The case served to clients is always DERIVED from: an extraction base (built once) + reviewer state.
# Reviewer state survives every recalculation; a failed recalculation rolls the change back.
LOCK = threading.RLock()
CASES: dict[str, dict] = {}
STATE: dict = {}
DEFAULT_PROPOSAL = {"application_cr": Decimal("595"), "oversubscription": Decimal("25")}   # demo reviewer inputs
ACTOR = r"^[\w .@'-]{1,64}$"
MAX_APPLICATION_CR = Decimal("100000")
MAX_OVERSUBSCRIPTION = Decimal("1000")
# Shared public demo only (unset locally): after this many idle minutes the next visitor gets a fresh case.
IDLE_RESET_MIN = float(os.environ.get("OFFERLEDGER_IDLE_RESET_MIN", "0") or 0)
DEMO_AUDIT_CAP = 500
_last_seen = time.monotonic()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _audit(actor: str, action: str, target: str, before=None, after=None, note=None) -> None:
    STATE["seq"] += 1
    STATE["audit"].append({"event_id": f"u{STATE['seq']}", "ts": _now(), "actor": actor, "action": action,
                           "target": target, "before": before, "after": after, "note": note})
    if IDLE_RESET_MIN and STATE["mode"] == "mock":
        del STATE["audit"][:-DEMO_AUDIT_CAP]     # keep a public demo from growing without limit


def _review_clock() -> dict | None:
    """Measured human time: from the first reviewer action to the last export after it (or the latest action)."""
    acts = [a for a in STATE["audit"] if a["actor"] != "system"]
    if not acts:
        return None
    start = acts[0]["ts"]
    exports = [a for a in STATE["audit"] if a["action"] == "EXPORT" and a["ts"] >= start]
    end = (exports[-1] if exports else acts[-1])["ts"]
    secs = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()
    return {"started_at": start, "ended_at": end, "minutes": round(secs / 60, 1), "actions": len(acts),
            "exported": bool(exports)}


def _render() -> dict:
    from .pipeline.case import derive
    from .pipeline.numbers import fmt
    b = STATE["base"]
    case = derive(b, STATE["proposal"]["application_cr"], STATE["proposal"]["oversubscription"],
                  STATE["internal"], STATE["policy_index"], STATE["overrides"], STATE["excluded"],
                  reconcile_refs=STATE["mode"] == "pipeline")
    for f in case["fields"]:
        r = STATE["reviews"].get(("field", f["field_id"]))
        if r:
            f.update(r)
        if f["field_id"] in STATE["overrides"]:
            v = STATE["overrides"][f["field_id"]]
            f["value"] = format(v.normalize(), "f") if isinstance(v, Decimal) else v
    for t in case["compliance"]:
        r = STATE["reviews"].get(("test", t["test_id"]))
        if r:
            t.update(r)
    confirmed = {fid for (kind, fid), r in STATE["reviews"].items() if r["review"] in ("ACCEPTED", "EDITED")}
    for e in case["exceptions"]:
        if e["related"] and all(x in confirmed for x in e["related"]):
            e["resolved"] = True            # a human confirmed every item this exception was about
    case["open_exceptions"] = sum(not e["resolved"] for e in case["exceptions"])
    case["audit"] = case["audit"] + STATE["audit"]
    case["mode"] = STATE["mode"]
    case["review_clock"] = _review_clock()
    return case


def _commit() -> dict:
    case = _render()                         # build completely first...
    CASES[case["case_id"]] = case            # ...then swap in one step
    return case


def _snapshot() -> dict:
    return {"proposal": dict(STATE["proposal"]), "overrides": dict(STATE["overrides"]), "excluded": set(STATE["excluded"]),
            "reviews": dict(STATE["reviews"]), "audit": list(STATE["audit"]), "seq": STATE["seq"]}


def _mutate(change) -> dict:
    """Apply a reviewer change and recalculate; on any failure restore the previous state."""
    with LOCK:
        snap = _snapshot()
        try:
            change()
            return _commit()
        except HTTPException:
            STATE.update(snap)
            raise
        except Exception as e:
            STATE.update(snap)
            raise HTTPException(500, f"recalculation failed and the change was rolled back: {type(e).__name__}")


def _load() -> None:
    from .pipeline.case import base_from_case, extract_base, load_internal
    from .policy.clauses import load_index
    with LOCK:
        STATE.clear()
        STATE.update(proposal=dict(DEFAULT_PROPOSAL), overrides={}, excluded=set(), reviews={}, audit=[], seq=0,
                     internal=None, policy_index=None, error=None, mode="mock")
        if USE_PIPELINE:
            try:
                STATE["policy_index"] = load_index(POLICY_INDEX)
                STATE["internal"] = load_internal(INTERNAL_INPUTS)
                STATE["base"] = extract_base(DATA_DIR, policy_index=STATE["policy_index"])
                STATE["mode"] = "pipeline"
                if STATE["policy_index"] is None:
                    STATE["error"] = ("policy extract not indexed: thresholds are not yet verified against the policy. "
                                      "Run 'python -m scripts.index_policy' in backend/ and restart")
            except Exception as e:   # never fail to start: fall back to the public demo data and say why
                STATE.update(policy_index=None, internal=None, error=f"pipeline unavailable: {type(e).__name__}: {e}"[:300])
        if STATE["mode"] == "mock":
            case = json.loads((MOCK_DIR / "case_tonbo.json").read_text(encoding="utf-8"))
            case.pop("_note", None)
            STATE["base"] = base_from_case(case)
        _commit()


_load()


@app.middleware("http")
async def reset_idle_demo(request, call_next):
    """On a shared demo, one visitor's edits must not greet the next one."""
    global _last_seen
    if IDLE_RESET_MIN and request.url.path.startswith("/api/cases"):
        now = time.monotonic()
        idle, _last_seen = now - _last_seen, now
        if idle > IDLE_RESET_MIN * 60 and STATE.get("mode") == "mock":
            _load()
    response = await call_next(request)
    if not request.url.path.startswith(("/api/", "/assets/")):
        response.headers["Cache-Control"] = "no-cache"      # the page itself: always pick up a new deploy
    return response


SUMMARY_KEYS = ["case_id", "issuer", "issue_type", "stage", "overall_status", "open_exceptions", "updated_at"]
SECTIONS = {"documents", "fields", "metrics", "compliance", "exceptions", "ic_note", "audit"}


class ReviewAction(BaseModel):
    action: Literal["ACCEPT", "EDIT", "REJECT"]
    reviewer: str = PField(pattern=ACTOR)
    value: Optional[str] = PField(default=None, max_length=200)
    comment: Optional[str] = PField(default=None, max_length=1000)


class Proposal(BaseModel):
    application_cr: str = PField(max_length=32)
    oversubscription: str = PField(max_length=32)
    reviewer: str = PField(pattern=ACTOR)


def _case(case_id: str) -> dict:
    if case_id not in CASES:
        raise HTTPException(404, f"case {case_id} not found")
    return CASES[case_id]


def _find(items: list[dict], key: str, item_id: str) -> dict:
    for item in items:
        if item[key] == item_id:
            return item
    raise HTTPException(404, f"{item_id} not found")


def _finite(raw: str, name: str) -> Decimal:
    try:
        v = Decimal(raw.strip().replace(",", ""))
    except (InvalidOperation, AttributeError):
        raise HTTPException(422, f"{name} must be a number")
    if not v.is_finite():
        raise HTTPException(422, f"{name} must be a finite number")
    return v


@app.get("/api/health")
def health():
    with LOCK:                               # a reset clears and rebuilds STATE
        return {"ok": True, "mode": STATE["mode"], "error": STATE.get("error")}


@app.post("/api/demo/reset")
def reset_demo():
    """Discard all reviewer edits. Demo data only: a live case keeps its audit trail."""
    with LOCK:
        if STATE["mode"] != "mock":
            raise HTTPException(409, "reset is only available on demo data")
        _load()
    return {"ok": True}


@app.post("/api/cases/{case_id}/proposal")
def set_proposal(case_id: str, body: Proposal):
    """Reviewer changes the bid amount / expected oversubscription; every check is recomputed and audited."""
    _case(case_id)
    app_cr = _finite(body.application_cr, "application_cr")
    over = _finite(body.oversubscription, "oversubscription")
    if not (Decimal(0) < app_cr <= MAX_APPLICATION_CR):
        raise HTTPException(422, f"application_cr must be above 0 and at most {MAX_APPLICATION_CR} (₹ Cr)")
    if not (Decimal(1) <= over <= MAX_OVERSUBSCRIPTION):
        raise HTTPException(422, f"oversubscription must be between 1 and {MAX_OVERSUBSCRIPTION} times")

    def change():
        p = STATE["proposal"]
        before = f"{p['application_cr']} Cr @ {p['oversubscription']}x"
        STATE["proposal"] = {"application_cr": app_cr, "oversubscription": over}
        _audit(body.reviewer, "SET_PROPOSAL", case_id, before, f"{app_cr} Cr @ {over}x")
    case = _mutate(change)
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
    data = build(case)
    with LOCK:
        _audit("system", "EXPORT", kind, note=f"overall {case['overall_status']}, {case['open_exceptions']} open exceptions")
        _commit()
    name = f"{case['issuer'].replace(' ', '_')}_{suffix}"
    return Response(data, media_type=media, headers={"Content-Disposition": f'attachment; filename="{name}"'})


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
    from .export.safe import csv_cell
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
                row[k] = csv_cell(", ".join(map(str, v)) if isinstance(v, list) else v)
            w.writerow(row)
        return buf.getvalue().encode("utf-8-sig")

    files = {
        "IPO_Working.xlsx": build_working(case),
        "IC_Note_DRAFT.docx": build_ic_note(case),
        "exception_report.csv": table(case["exceptions"], ["exception_id", "severity", "kind", "message", "related", "resolved"]),
        "compliance_tests.csv": table(case["compliance"], ["test_id", "rule", "threshold", "actual", "status", "explanation", "policy_ref", "basis", "basis_type", "review"]),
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
                "review_clock": case.get("review_clock"),
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "sources": [{"name": d["name"], "sha256": d.get("sha256")} for d in case["documents"]],
                "files": {n: hashlib.sha256(b).hexdigest() for n, b in files.items()}}
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items():
            z.writestr(n, b)
        z.writestr("manifest.json", json.dumps(manifest, indent=1, ensure_ascii=False))
    with LOCK:
        _audit("system", "EXPORT", "ic_pack", note=f"{len(files)} files + manifest")
        _commit()
    name = f"{case['issuer'].replace(' ', '_')}_IC_Pack.zip"
    return Response(buf.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.post("/api/lab/run")
def run_robustness_lab():
    if STATE["mode"] != "pipeline":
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
    if not _DOCS and STATE["mode"] == "pipeline":
        from .pipeline.ingest import ingest_folder
        _DOCS.update(ingest_folder(DATA_DIR))
    return _DOCS


def find_value_rects(pg, q: str | None, ctx: str | None) -> list:
    """Locate the cited value on the page. Short values ("700", "21") occur many times, so find the phrase that
    leads up to the value in the citation snippet, then pick the occurrence of the value that lies on that phrase."""
    q = (q or "").strip()
    if not q:
        return []
    hits = pg.search_for(q[:120]) or (pg.search_for(q.replace(",", "")) if "," in q else [])
    if len(hits) <= 1 or not ctx:
        return hits[:1]
    i = ctx.find(q)
    if i >= 0:
        for span in (60, 40, 28, 18, 12):
            phrase = ctx[max(0, i + len(q) - span): i + len(q)].strip()
            if len(phrase) <= len(q):
                continue
            lines = pg.search_for(phrase)          # one rect per line segment of every match
            on_phrase = [h for h in hits if any(h.intersects(l) for l in lines)]
            if on_phrase:
                return on_phrase[:1]
    return hits[:1]


@app.get("/api/documents/{doc_id}/pages/{page}.png")
def page_image(doc_id: str, page: int, q: Optional[str] = None, box: Optional[str] = None, dpi: int = 110,
               ctx: Optional[str] = None):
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
        rects = find_value_rects(pg, q, (ctx or "")[:400])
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
    """ACCEPT confirms the shown value; EDIT replaces it (reason required) and recalculates;
    REJECT removes it from every calculation until a reviewer supplies a value."""
    f = _find(_case(case_id)["fields"], "field_id", field_id)
    before = f["value"]
    if body.action == "EDIT":
        if body.value is None or not body.value.strip():
            raise HTTPException(422, "EDIT needs a value")
        if not body.comment or not body.comment.strip():
            raise HTTPException(422, "EDIT needs a comment explaining the change")
        new = body.value.strip() if f["unit"] in ("TEXT", "DATE") else _finite(body.value, "value")

    def change():
        key = ("field", field_id)
        if body.action == "EDIT":
            STATE["overrides"][field_id] = new
            STATE["excluded"].discard(field_id)
            STATE["reviews"][key] = {"review": "EDITED", "reviewer": body.reviewer, "comment": body.comment}
            after = format(new.normalize(), "f") if isinstance(new, Decimal) else new
        elif body.action == "REJECT":
            STATE["overrides"].pop(field_id, None)
            STATE["excluded"].add(field_id)
            STATE["reviews"][key] = {"review": "REJECTED", "reviewer": body.reviewer, "comment": body.comment}
            after = "excluded from calculations"
        else:
            STATE["excluded"].discard(field_id)
            STATE["reviews"][key] = {"review": "ACCEPTED", "reviewer": body.reviewer, "comment": body.comment}
            after = before
        _audit(body.reviewer, body.action, field_id, before, after, body.comment)
    case = _mutate(change)
    return _find(case["fields"], "field_id", field_id)


@app.post("/api/cases/{case_id}/compliance/{test_id}/review")
def review_test(case_id: str, test_id: str, body: ReviewAction):
    t = _find(_case(case_id)["compliance"], "test_id", test_id)
    if body.action == "EDIT":
        raise HTTPException(422, "a compliance result cannot be edited: change its inputs instead")

    def change():
        STATE["reviews"][("test", test_id)] = {"review": "ACCEPTED" if body.action == "ACCEPT" else "REJECTED",
                                               "reviewer": body.reviewer, "comment": body.comment}
        _audit(body.reviewer, body.action, test_id, t["status"], t["status"], body.comment)
    case = _mutate(change)
    return _find(case["compliance"], "test_id", test_id)


# Serve the built workbench (frontend/dist) from the same origin in production. Mounted last so /api wins.
_DIST = ROOT / "frontend" / "dist"
if _DIST.exists():
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="workbench")
