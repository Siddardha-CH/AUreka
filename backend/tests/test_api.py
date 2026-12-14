from fastapi.testclient import TestClient

from app.main import app, _load

client = TestClient(app)


def setup_function():
    _load()


def test_list_cases():
    r = client.get("/api/cases")
    assert r.status_code == 200
    assert r.json()[0]["case_id"] == "tonbo"


def test_sections():
    for s in ["documents", "fields", "metrics", "compliance", "exceptions", "ic-note", "audit"]:
        assert client.get(f"/api/cases/tonbo/{s}").status_code == 200
    assert client.get("/api/cases/tonbo/nope").status_code == 404


def test_edit_field_writes_audit():
    n = len(client.get("/api/cases/tonbo/audit").json())
    r = client.post("/api/cases/tonbo/fields/anchor_shares/review",
                    json={"action": "EDIT", "reviewer": "r1", "value": "3648000", "comment": "test edit"})
    assert r.status_code == 200 and r.json()["value"] == "3648000" and r.json()["review"] == "EDITED"
    audit = client.get("/api/cases/tonbo/audit").json()
    assert len(audit) == n + 1 and audit[-1]["before"] == "3648013"


def test_edit_without_comment_rejected():
    r = client.post("/api/cases/tonbo/fields/anchor_shares/review",
                    json={"action": "EDIT", "reviewer": "r1", "value": "1"})
    assert r.status_code == 422


def test_exports_open_and_are_audited():
    from io import BytesIO
    import docx
    import openpyxl
    n = len(client.get("/api/cases/tonbo/audit").json())
    x = client.get("/api/cases/tonbo/export/working.xlsx")
    assert x.status_code == 200 and "attachment" in x.headers["content-disposition"]
    wb = openpyxl.load_workbook(BytesIO(x.content))
    assert {"Inputs", "IPO Working", "Financials", "Compliance", "Exceptions", "Audit Trail", "Sources"} <= set(wb.sheetnames)
    assert str(wb["IPO Working"]["C6"].value).startswith("=")          # live formula, not a pasted number
    w = client.get("/api/cases/tonbo/export/ic-note.docx")
    assert w.status_code == 200
    text = "\n".join(p.text for p in docx.Document(BytesIO(w.content)).paragraphs)
    assert "DECISION SUPPORT ONLY" in text and "does not generate an investment recommendation" in text
    audit = client.get("/api/cases/tonbo/audit").json()
    assert [a["action"] for a in audit[n:]] == ["EXPORT", "EXPORT"]


def test_ic_pack_has_manifest_with_hashes():
    import hashlib, io, json, zipfile
    r = client.get("/api/cases/tonbo/export/ic-pack.zip")
    assert r.status_code == 200
    z = zipfile.ZipFile(io.BytesIO(r.content))
    m = json.loads(z.read("manifest.json"))
    for name, digest in m["files"].items():
        assert hashlib.sha256(z.read(name)).hexdigest() == digest


def test_evaluation_endpoint_serves_public_summary():
    r = client.get("/api/evaluation")
    assert r.status_code == 200 and r.json()["robustness"]["total"] == 12


def test_page_route_exists_in_mock_mode():
    # 404 (no PDFs in demo mode), never 422: a 422 means the route signature is wrong
    assert client.get("/api/documents/any_doc/pages/1.png", params={"q": "x"}).status_code == 404
