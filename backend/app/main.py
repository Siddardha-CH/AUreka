"""OfferLedger API. Serves the shared mock data until the real pipeline is wired in."""
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

MOCK_DIR = Path(__file__).resolve().parents[2] / "contracts" / "mock"

app = FastAPI(title="OfferLedger API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory store, loaded from mock files at startup.
CASES: dict[str, dict] = {}


def _load() -> None:
    CASES.clear()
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


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/cases")
def list_cases():
    return [{k: c[k] for k in SUMMARY_KEYS} for c in CASES.values()]


@app.get("/api/cases/{case_id}")
def get_case(case_id: str):
    return _case(case_id)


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
