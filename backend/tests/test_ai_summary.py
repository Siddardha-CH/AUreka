"""Number guard and fallback behaviour of the AI summary. Uses a fake client: no network, no spend."""
import json
from types import SimpleNamespace as NS

from app.ai.summary import build_summary, guard
from app.pipeline.ingest import Document, Page


def _rhp():
    pages = [Page(number=i, text="filler", scanned=False, width=1, height=1) for i in range(1, 60)]
    pages[49].text = "50 Overview We are a defence electronics maker with 28,000 systems in 24 countries. More text follows here."
    return {"rhp": Document(doc_id="rhp", name="rhp.pdf", path=None, doc_type="RHP", source_rank=1,
                            classification="PUBLIC", sha256="abc", ingested_at="", pages=pages)}


class FakeClient:
    def __init__(self, payload):
        self.beta = NS(messages=NS(create=lambda **kw: NS(stop_reason="end_turn",
                                                           content=[NS(type="text", text=json.dumps(payload))])))


def test_guard_rejects_invented_numbers():
    text = {50: "systems in 24 countries with 28,000 deployed"}
    assert guard("Deployed 28,000 systems in 24 countries.", 50, text)[0]
    ok, why = guard("Deployed 30,000 systems.", 50, text)
    assert not ok and "30000" in why
    assert not guard("Fine sentence.", 7, text)[0]          # page not provided


def test_ai_draft_is_filtered_by_guard():
    payload = {"sections": [{"id": "business", "sentences": [
        {"text": "The company has 28,000 systems in 24 countries.", "page": 50},
        {"text": "Revenue grew 300% last year.", "page": 50},          # invented number
        {"text": "It is a defence electronics maker.", "page": 99},    # page never provided
    ]}]}
    s = build_summary(_rhp(), use_ai=True, client=FakeClient(payload))
    assert s["mode"] == "ai"
    assert [x["text"] for x in s["sections"][0]["sentences"]] == ["The company has 28,000 systems in 24 countries."]
    assert len(s["rejected"]) == 2


def test_failure_falls_back_to_extractive():
    class Broken:
        beta = NS(messages=NS(create=lambda **kw: (_ for _ in ()).throw(ConnectionError("offline"))))
    s = build_summary(_rhp(), use_ai=True, client=Broken())
    assert s["mode"] == "extractive" and "ConnectionError" in s["note"]
