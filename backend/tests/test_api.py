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
    r = client.post("/api/cases/tonbo/fields/f_anchor_amount/review",
                    json={"action": "EDIT", "reviewer": "r1", "value": "358.50", "comment": "NSE figure confirmed"})
    assert r.status_code == 200 and r.json()["value"] == "358.50" and r.json()["review"] == "EDITED"
    audit = client.get("/api/cases/tonbo/audit").json()
    assert len(audit) == n + 1 and audit[-1]["before"] == "360.00"


def test_edit_without_comment_rejected():
    r = client.post("/api/cases/tonbo/fields/f_anchor_amount/review",
                    json={"action": "EDIT", "reviewer": "r1", "value": "1"})
    assert r.status_code == 422
