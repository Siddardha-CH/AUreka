from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app)
EDIT = {"action": "EDIT", "reviewer": "visitor", "value": "3648000", "comment": "public edit"}


def setup_function():
    main._load()


def _edit():
    assert client.post("/api/cases/tonbo/fields/anchor_shares/review", json=EDIT).status_code == 200


def _value():
    return next(f["value"] for f in client.get("/api/cases/tonbo/fields").json() if f["field_id"] == "anchor_shares")


def test_reset_discards_edits_and_audit():
    n = len(client.get("/api/cases/tonbo/audit").json())
    _edit()
    assert client.post("/api/demo/reset").status_code == 200
    assert _value() == "3648013"
    assert len(client.get("/api/cases/tonbo/audit").json()) == n


def test_reset_refused_on_live_case(monkeypatch):
    _edit()
    monkeypatch.setitem(main.STATE, "mode", "pipeline")
    assert client.post("/api/demo/reset").status_code == 409
    assert main.STATE["overrides"]


def test_idle_reset_only_when_configured(monkeypatch):
    _edit()
    monkeypatch.setattr(main, "_last_seen", main.time.monotonic() - 3600)
    assert _value() == "3648000"                      # off by default
    monkeypatch.setattr(main, "IDLE_RESET_MIN", 30.0)
    monkeypatch.setattr(main, "_last_seen", main.time.monotonic() - 60)
    assert _value() == "3648000"                      # still in use
    monkeypatch.setattr(main, "_last_seen", main.time.monotonic() - 3600)
    assert _value() == "3648013"


def test_public_audit_is_capped(monkeypatch):
    monkeypatch.setattr(main, "IDLE_RESET_MIN", 30.0)
    monkeypatch.setattr(main, "DEMO_AUDIT_CAP", 2)
    for _ in range(4):
        _edit()
    assert len(main.STATE["audit"]) == 2


def test_review_clock_measures_first_action_to_export():
    assert client.get("/api/cases/tonbo").json()["review_clock"] is None
    client.get("/api/cases/tonbo/export/working.xlsx")      # a system export before any review does not start it
    assert client.get("/api/cases/tonbo").json()["review_clock"] is None
    _edit()
    rc = client.get("/api/cases/tonbo").json()["review_clock"]
    assert rc["actions"] == 1 and rc["exported"] is False and rc["minutes"] == 0
    client.get("/api/cases/tonbo/export/ic-pack.zip")
    rc = client.get("/api/cases/tonbo").json()["review_clock"]
    assert rc["exported"] is True and rc["ended_at"] >= rc["started_at"]


def test_page_is_revalidated_but_api_is_not_forced():
    from pathlib import Path
    if not (Path(main.ROOT) / "frontend" / "dist").exists():
        return
    assert client.get("/").headers.get("cache-control") == "no-cache"
    assert client.get("/api/health").headers.get("cache-control") is None
