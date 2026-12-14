"""Regression tests for bugs found in the hardening pass. Demo-mode data, so they run anywhere."""
import copy
import hashlib
import io
import threading
import zipfile

import docx
import openpyxl
import pytest
from fastapi.testclient import TestClient

import app.main as m

client = TestClient(m.app)
CASE = "/api/cases/tonbo"


@pytest.fixture(autouse=True)
def fresh():
    m._load()
    yield
    m._load()


def field(fid):
    return next(f for f in client.get(f"{CASE}/fields").json() if f["field_id"] == fid)


def metric(mid):
    return next(x for x in client.get(f"{CASE}/metrics").json() if x["metric_id"] == mid)


def test_edit_flows_into_calculations():
    before = metric("pat_margin_fy26")["value"]
    r = client.post(f"{CASE}/fields/pat_fy26/review", json={"action": "EDIT", "reviewer": "qa", "value": "60", "comment": "restated"})
    assert r.status_code == 200
    assert metric("pat_margin_fy26")["value"] != before


def test_reviews_survive_a_proposal_change():
    client.post(f"{CASE}/fields/lot_size/review", json={"action": "ACCEPT", "reviewer": "qa"})
    assert client.post(f"{CASE}/proposal", json={"application_cr": "500", "oversubscription": "20", "reviewer": "qa"}).status_code == 200
    assert field("lot_size")["review"] == "ACCEPTED"


def test_rejected_value_is_excluded_everywhere():
    client.post(f"{CASE}/fields/price_band_upper/review", json={"action": "REJECT", "reviewer": "qa"})
    assert metric("mcap_upper")["value"] is None
    t = next(t for t in client.get(f"{CASE}/compliance").json() if t["test_id"] == "t_mcap")
    assert t["status"] == "MANUAL_REVIEW"
    wb = openpyxl.load_workbook(io.BytesIO(client.get(f"{CASE}/export/working.xlsx").content))
    assert "REJECTED" in [c.value for row in wb["Inputs"].iter_rows() for c in row]
    note = docx.Document(io.BytesIO(client.get(f"{CASE}/export/ic-note.docx").content))
    text = "\n".join(c.text for t in note.tables for r in t.rows for c in r.cells)
    assert "None" not in text


@pytest.mark.parametrize("app_cr,over,status", [
    ("NaN", "25", 422), ("Infinity", "25", 422), ("0", "25", 422), ("-5", "25", 422), ("100001", "25", 422),
    ("595", "0.5", 422), ("595", "1001", 422), ("", "25", 422), ("abc", "25", 422),
    ("1,000", "25", 200), (" 595 ", "25", 200), ("100000", "1", 200),
])
def test_proposal_validation(app_cr, over, status):
    r = client.post(f"{CASE}/proposal", json={"application_cr": app_cr, "oversubscription": over, "reviewer": "qa"})
    assert r.status_code == status
    assert client.get(f"{CASE}").status_code == 200          # a bad request never takes the case down


@pytest.mark.parametrize("body", [
    {"action": "EDIT", "reviewer": "qa", "value": "abc", "comment": "x"},     # non-numeric for ₹ Cr
    {"action": "EDIT", "reviewer": "qa", "value": "  ", "comment": "x"},
    {"action": "EDIT", "reviewer": "qa", "value": "5", "comment": "  "},
    {"action": "ACCEPT", "reviewer": ""},
    {"action": "ACCEPT", "reviewer": "<script>"},
    {"action": "ACCEPT", "reviewer": "a" * 65},
    {"action": "ACCEPT", "reviewer": "qa", "comment": "x" * 1001},
])
def test_review_validation(body):
    assert client.post(f"{CASE}/fields/pat_fy26/review", json=body).status_code == 422


def test_compliance_result_cannot_be_edited():
    r = client.post(f"{CASE}/compliance/t_rating/review", json={"action": "EDIT", "reviewer": "qa", "value": "PASS", "comment": "x"})
    assert r.status_code == 422


def test_excel_never_turns_text_into_formulas():
    from app.export.excel import build_working
    case = copy.deepcopy(m.CASES["tonbo"])
    next(f for f in case["fields"] if f["field_id"] == "brlms")["value"] = '=HYPERLINK("http://evil","x")'
    wb = openpyxl.load_workbook(io.BytesIO(build_working(case)))
    for name in ("Inputs", "Compliance", "Exceptions", "Audit Trail", "Sources"):
        assert not [c for row in wb[name].iter_rows() for c in row if c.data_type == "f"], name


def test_csv_formula_injection_neutralised():
    from app.export.safe import csv_cell
    assert csv_cell("=1+1") == "'=1+1" and csv_cell("@SUM(A1)") == "'@SUM(A1)" and csv_cell("+cmd") == "'+cmd"
    assert csv_cell("-17.737") == "-17.737" and csv_cell("(3.20)") == "(3.20)" and csv_cell("normal") == "normal"


def test_control_characters_do_not_break_exports():
    from app.export.excel import build_working
    from app.export.word import build_ic_note
    case = copy.deepcopy(m.CASES["tonbo"])
    next(f for f in case["fields"] if f["field_id"] == "brlms")["value"] = "JM\x00Financial\x0b\x1f"
    build_working(case)
    build_ic_note(case)


def test_exports_survive_missing_everything():
    from app.export.excel import build_working
    from app.export.word import build_ic_note
    case = copy.deepcopy(m.CASES["tonbo"])
    for f in case["fields"]:
        f["value"], f["citations"] = None, []
    for x in case["metrics"]:
        x["value"] = None
    build_working(case)
    build_ic_note(case)


def test_concurrent_reviews_are_serialised():
    n0 = len(client.get(f"{CASE}/audit").json())
    errs = []

    def worker(i):
        r = client.post(f"{CASE}/fields/lot_size/review", json={"action": "ACCEPT", "reviewer": f"r{i}"})
        if r.status_code != 200:
            errs.append(r.status_code)
    ts = [threading.Thread(target=worker, args=(i,)) for i in range(30)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    audit = client.get(f"{CASE}/audit").json()
    assert not errs
    assert len(audit) - n0 == 30
    assert len({a["event_id"] for a in audit}) == len(audit)


def test_recalculation_loop_is_stable():
    ex0 = len(client.get(f"{CASE}/exceptions").json())
    for i in range(50):
        assert client.post(f"{CASE}/proposal", json={"application_cr": str(100 + i), "oversubscription": "25", "reviewer": "loop"}).status_code == 200
    client.post(f"{CASE}/proposal", json={"application_cr": "595", "oversubscription": "25", "reviewer": "loop"})
    assert len(client.get(f"{CASE}/exceptions").json()) == ex0          # derived state does not accumulate
    for _ in range(3):
        z = zipfile.ZipFile(io.BytesIO(client.get(f"{CASE}/export/ic-pack.zip").content))
        man = __import__("json").loads(z.read("manifest.json"))
        assert all(hashlib.sha256(z.read(n)).hexdigest() == h for n, h in man["files"].items())


def test_confirming_a_conflicted_value_resolves_its_exception():
    with m.LOCK:   # simulate a source conflict on OFS shares in the extraction base
        m.STATE["base"]["exceptions"].append({"exception_id": "", "severity": "HIGH", "kind": "SOURCE_CONFLICT",
                                              "message": "test conflict", "related": ["ofs_shares"], "resolved": False})
        m._commit()
    open0 = client.get(CASE).json()["open_exceptions"]
    assert any(e["kind"] == "SOURCE_CONFLICT" and not e["resolved"] for e in client.get(f"{CASE}/exceptions").json())
    client.post(f"{CASE}/fields/ofs_shares/review", json={"action": "ACCEPT", "reviewer": "qa"})
    ex = [e for e in client.get(f"{CASE}/exceptions").json() if e["kind"] == "SOURCE_CONFLICT"]
    assert ex and all(e["resolved"] for e in ex)
    assert client.get(CASE).json()["open_exceptions"] == open0 - 1
    client.post(f"{CASE}/fields/ofs_shares/review", json={"action": "REJECT", "reviewer": "qa"})
    assert not any(e["resolved"] for e in client.get(f"{CASE}/exceptions").json() if e["kind"] == "SOURCE_CONFLICT")


def test_lineage_has_no_cycles():
    ids = {x["metric_id"]: x["inputs"] for x in m.CASES["tonbo"]["metrics"]}

    def depth(n, seen):
        assert n not in seen, f"cycle through {n}"
        return 1 + max((depth(i, seen | {n}) for i in ids.get(n, [])), default=0)
    assert max(depth(k, frozenset()) for k in ids) < 10


def test_corrupt_pdf_is_skipped_and_reported(tmp_path):
    from app.pipeline.ingest import ingest_folder
    (tmp_path / "02_Public_Input_Data").mkdir()
    (tmp_path / "02_Public_Input_Data" / "broken RHP.pdf").write_bytes(b"%PDF-1.4 garbage")
    errors = []
    assert ingest_folder(tmp_path, errors=errors) == {}
    assert errors and "broken RHP.pdf" in errors[0]["name"]
