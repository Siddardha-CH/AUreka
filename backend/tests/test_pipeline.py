"""End-to-end on the real UC2 package. Skipped when data/uc2 is absent (e.g. CI, public clones)."""
from decimal import Decimal as D
from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[2] / "data" / "uc2"
pytestmark = pytest.mark.skipif(not DATA.exists(), reason="UC2 data package not present")


@pytest.fixture(scope="module")
def case():
    from app.pipeline.case import build_case
    return build_case(DATA, D(595), D(25))


def test_every_field_found_and_cited(case):
    for f in case["fields"]:
        assert f["value"] is not None, f["field_id"]
        assert f["citations"] and all(c["page"] >= 1 for c in f["citations"]), f["field_id"]


def test_key_values_match_expected_output(case):
    v = {f["field_id"]: f["value"] for f in case["fields"]}
    assert v["ofs_shares"] == "12174046" and v["anchor_shares"] == "3648013"
    assert v["price_band_upper"] == "700" and v["lot_size"] == "21"
    assert v["pat_fy26"] == "50.88" and v["diluted_eps_fy26"] == "8.88"
    assert v["revenue_fy26"] == "362.648"   # unrounded: 3,626.48 mn ÷ 10


def test_anchor_cited_from_anchor_filing(case):
    f = next(f for f in case["fields"] if f["field_id"] == "anchor_shares")
    assert f["citations"][0]["doc_id"].startswith("anchor_intimation")


def test_only_public_documents_used(case):
    assert all(d["classification"] == "PUBLIC" for d in case["documents"])


def test_no_false_conflicts(case):
    assert not [f["field_id"] for f in case["fields"] if f["conflict"]]


def test_every_highlight_lands_on_the_cited_occurrence(case):
    """Short values ("700", "21") appear many times on a page; the highlight must be the one in the cited phrase."""
    import pymupdf
    from app.main import find_value_rects
    from app.pipeline.ingest import ingest_folder
    docs = ingest_folder(DATA)
    for f in case["fields"]:
        for ct in f["citations"]:
            with pymupdf.open(docs[ct["doc_id"]].path) as pdf:
                pg = pdf[ct["page"] - 1]
                occ = pg.search_for(ct["raw"]) or pg.search_for(ct["raw"].replace(",", ""))
                got = find_value_rects(pg, ct["raw"], ct["snippet"])
                assert got and got[0] in occ, (f["field_id"], ct["doc_id"])
                if len(occ) > 1:
                    i = ct["snippet"].find(ct["raw"])
                    lines = pg.search_for(ct["snippet"][max(0, i + len(ct["raw"]) - 28): i + len(ct["raw"])].strip())
                    assert any(got[0].intersects(l) for l in lines), (f["field_id"], ct["doc_id"], ct["raw"])


def test_page_image_route_renders_and_highlights():
    import os
    os.environ["OFFERLEDGER_MODE"] = "auto"
    import importlib
    import app.main as m
    importlib.reload(m)
    from fastapi.testclient import TestClient
    c = TestClient(m.app)
    r = c.get("/api/documents/issue_information_nse_india/pages/2.png",
              params={"q": "21", "ctx": "Bid Lot 21 Equity Shares"})
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.headers["x-highlights"] == "1"
    assert c.get("/api/documents/issue_information_nse_india/pages/999.png").status_code == 404
    os.environ["OFFERLEDGER_MODE"] = "mock"
    importlib.reload(m)
