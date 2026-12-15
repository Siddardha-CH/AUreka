"""Run the full pipeline with timings, the robustness lab and an OCR benchmark; write the evaluation report.

Writes outputs/Evaluation_Report.md (local) and docs/EVALUATION.md (counts and rates only, safe to commit).
"""
import json
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal
from io import BytesIO
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "uc2"


def ocr_benchmark(rhp):
    import difflib, re
    from app.pipeline.ocr import ocr_page
    sims, hit, tot = [], 0, 0
    for pno in (94, 111):
        truth = " ".join(rhp.pages[pno - 1].text.split())
        ocr = " ".join(l.text for l in ocr_page(rhp, pno))
        n = lambda s: re.sub(r"\s+", "", s)
        sims.append(difflib.SequenceMatcher(None, n(truth), n(ocr), autojunk=False).ratio())
        nums = re.findall(r"\(?[\d,]+\.\d+\)?", truth)
        got = set(re.findall(r"\(?[\d,]+\.\d+\)?", ocr))
        hit += sum(1 for x in nums if x in got); tot += len(nums)
    return {"char_similarity": f"{min(sims):.3f}–{max(sims):.3f}", "numbers": f"{hit}/{tot}"}


def usability_checks():
    """Drive the real API the way a reviewer does: correct, approve, reject, regenerate, inspect history."""
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    base = "/api/cases/tonbo"
    get = lambda: c.get(base).json()
    val = lambda case, mid: next(m["value"] for m in case["metrics"] if m["metric_id"] == mid)
    before = get()
    note0 = c.get(f"{base}/export/ic-note.docx").content
    edit = c.post(f"{base}/fields/pat_fy26/review", json={"action": "EDIT", "reviewer": "evaluator", "value": "60", "comment": "evaluation run"})
    after = get()
    note1 = c.get(f"{base}/export/ic-note.docx").content
    no_reason = c.post(f"{base}/fields/pat_fy26/review", json={"action": "EDIT", "reviewer": "evaluator", "value": "61"})
    ok = c.post(f"{base}/fields/revenue_fy26/review", json={"action": "ACCEPT", "reviewer": "evaluator"})
    rej = c.post(f"{base}/fields/symbol/review", json={"action": "REJECT", "reviewer": "evaluator", "comment": "evaluation run"})
    audit = [a for a in get()["audit"] if a["actor"] == "evaluator"]
    ed = next((a for a in audit if "pat_fy26" in a["target"]), {})
    checks = [("correct a value and recalculate", edit.status_code == 200 and val(before, "pat_margin_fy26") != val(after, "pat_margin_fy26")),
              ("reason required for a correction", no_reason.status_code == 422),
              ("approve", ok.status_code == 200), ("reject", rej.status_code == 200),
              ("regenerate the IC note", docx_text(note0) != docx_text(note1)),
              ("inspect history with before/after, user, reason, time", bool(len(audit) == 3 and ed.get("before") and ed.get("after") and ed.get("ts") and ed.get("note")))]
    return {"passed": sum(p for _, p in checks), "total": len(checks), "checks": [{"name": n, "passed": bool(p)} for n, p in checks]}


def docx_text(b):
    import docx
    return "\n".join(c.text for t in docx.Document(BytesIO(b)).tables for r in t.rows for c in r.cells)


if __name__ == "__main__":
    import docx
    from app.export.excel import build_working
    from app.export.word import build_ic_note
    from app.lab.evaluate import evaluate, to_markdown
    from app.lab.robustness import run_lab
    from app.pipeline.case import build_case, load_internal
    from app.pipeline.ingest import ingest_folder
    from app.policy.clauses import load_index

    timings = {}
    t = time.perf_counter(); docs = ingest_folder(DATA); timings["ingest (8 PDFs, 609 pages)"] = time.perf_counter() - t
    t = time.perf_counter()
    case = build_case(DATA, Decimal("595"), Decimal("25"), internal=load_internal(ROOT / "data" / "internal_inputs.json"),
                      policy_index=load_index(ROOT / "data" / "policy_index.json"), reconcile_refs=True,
                      docs={k: d for k, d in docs.items()})
    timings["extract + calculate + policy + reconcile + summary"] = time.perf_counter() - t
    t = time.perf_counter(); xlsx = build_working(case); note = build_ic_note(case); timings["generate Excel + Word"] = time.perf_counter() - t
    headings = [p.text for p in docx.Document(BytesIO(note)).paragraphs if p.runs and p.runs[0].bold]
    lab = run_lab(DATA)
    rhp = next(d for d in docs.values() if d.doc_type == "RHP")
    ev = evaluate(case, timings, lab, ocr_benchmark(rhp), headings, usability_checks())
    md = to_markdown(ev, datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    (ROOT / "outputs").mkdir(exist_ok=True)
    (ROOT / "outputs" / "Evaluation_Report.md").write_text(md, encoding="utf-8")
    (ROOT / "outputs" / "evaluation.json").write_text(json.dumps(ev, ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / "docs" / "EVALUATION.md").write_text(md, encoding="utf-8")
    print(md)
