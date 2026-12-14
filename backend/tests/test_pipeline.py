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
