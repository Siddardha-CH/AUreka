"""Regressions for the team review of 15 Dec 2026. Policy lines here are synthetic, not real policy text."""
import json
import re
from decimal import Decimal as D
from io import BytesIO
from pathlib import Path

import docx

from app.ai.summary import mask_personal
from app.export.word import build_ic_note
from app.lab.evaluate import to_markdown
from app.pipeline.calc import compute
from app.pipeline.case import apply_proposal
from app.policy.clauses import match_rule_windows
from app.policy.engine import evaluate, load_rules

ROOT = Path(__file__).resolve().parents[2]
RULES = {r["rule_id"]: r for r in load_rules()["rules"]}
MOCK = json.loads((ROOT / "contracts" / "mock" / "case_tonbo.json").read_text(encoding="utf-8"))
TONBO = {"fresh_issue_shares": D(0), "ofs_shares": D(12174046), "pre_issue_shares": D(57282100),
         "post_issue_shares": D(57282100), "price_band_lower": D(665), "price_band_upper": D(700),
         "diluted_eps_fy26": D("8.88"), "lot_size": D(21), "credit_rating": "Crisil BBB+/Stable",
         "pat_fy26": D(50), "pat_fy25": D(70), "pat_fy24": D(68)}


def _eval(app, over, internal=None):
    c = compute(dict(TONBO))
    apply_proposal(c, D(app), D(over))
    return {t["test_id"]: t for t in evaluate(c, internal)}


def _page(*lines):
    return {1: [(l, 0.98) for l in lines]}


def test_glued_ocr_amount_is_found():
    assert match_rule_windows(RULES["group_concentration"], _page("Allotment concentration in one industry or group up to Rs50crore")).page == 1


def test_group_concentration_is_not_evidence_for_the_per_issue_cap():
    m = match_rule_windows(RULES["max_allotment"], _page("Allotment concentration in one industry or group up to Rs 50 crore"))
    assert m.page is None and m.related["page"] == 1


def test_larger_numbers_do_not_match_glued_thresholds():
    assert match_rule_windows(RULES["max_allotment"], _page("Maximum allotment Rs 250 crore or Rs 1,50 crore")).page is None
    assert match_rule_windows(RULES["free_float"], _page("Free float 110% or 2.10%")).page is None


def test_sme_section_is_not_evidence_for_a_mainboard_issue():
    pages = _page("Criteria for SME IPO", "Free float of at least 10% of capital")
    m = match_rule_windows(RULES["free_float"], pages)
    assert m.page is None and m.related["sme_section"]
    assert match_rule_windows(RULES["free_float"], pages, sme_issue=True).page == 1


def test_group_concentration_needs_existing_holdings():
    t = _eval(595, 25)["t_group_concentration"]
    assert t["status"] == "MANUAL_REVIEW" and "26.20" in t["explanation"]
    assert _eval(595, 25, {"industry_group_held_cr": "20"})["t_group_concentration"]["status"] == "PASS"
    assert _eval(595, 25, {"industry_group_held_cr": "30"})["t_group_concentration"]["status"] == "FAIL"
    assert _eval(2000, 25)["t_group_concentration"]["status"] == "FAIL"      # alone above the cap


def test_stop_loss_check_shows_exit_level():
    assert "665.00" in _eval(595, 25)["t_stop_loss"]["actual"]


def test_holding_limit_is_strictly_below_one_percent():
    assert RULES["max_holding"]["strict"] is True


def test_every_rule_states_its_source():
    assert all(r.get("basis") and r.get("basis_type") for r in RULES.values())


def test_mask_personal():
    s = ("Asha Rao, born on May 3, 1980, aged 46 years, is the Director. Her permanent residence is at Flat No. 4, "
         "Lake Road, Pune 411 001, Maharashtra, India. She holds 10 shares. PAN: ABCDE1234F")
    out = mask_personal(s)
    assert "Asha Rao" in out and "is the Director." in out and "She holds 10 shares." in out
    assert not re.search(r"Lake Road|1980|aged|ABCDE", out)


def test_no_home_address_or_birth_date_in_public_demo_or_note():
    note = docx.Document(BytesIO(build_ic_note(MOCK)))
    text = " ".join([p.text for p in note.paragraphs] + [c.text for t in note.tables for r in t.rows for c in r.cells])
    for blob in (text, json.dumps(MOCK, ensure_ascii=False)):
        assert not re.search(r"permanent residence|residential address|\bborn on\b|\baged \d", blob, re.I)


def test_evaluation_reports_all_seven_criteria_and_no_untimed_productivity_claim():
    ev = json.loads((ROOT / "contracts" / "mock" / "evaluation.json").read_text(encoding="utf-8"))
    md = to_markdown(ev, "test")
    weights = [int(x) for x in re.findall(r"^\| [^|]+\((\d+)%\) \|", md, re.M)]
    assert len(weights) == 7 and sum(weights) == 100
    assert "99.9" not in md and "assumption" in md
