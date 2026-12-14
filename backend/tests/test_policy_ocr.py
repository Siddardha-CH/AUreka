"""Clause locating and evidence rules. Uses synthetic policy lines written for the test (no real policy text)."""
from decimal import Decimal as D

from app.pipeline.calc import compute
from app.pipeline.case import apply_proposal
from app.policy.clauses import build_clauses, match_rule_windows
from app.policy.engine import evaluate, load_rules

PAGES = {
    1: [("Investment Policy (synthetic test text)", 0.99), ("1.1 Scope of the policy", 0.98)],
    2: [("2.1 Eligibility for IPO investment", 0.99),
        ("The issuer should carry a long term credit rating of BBB- or above with stable outlook.", 0.97),
        ("Post issue market capitalisation should be at least Rs 2,000 crore.", 0.96),
        ("2.2 Holding limits", 0.99),
        ("Holding shall not exceed 1% of post issue paid up capital.", 0.95)],
}
RULES = {r["rule_id"]: r for r in load_rules()["rules"]}
TONBO = {"fresh_issue_shares": D(0), "ofs_shares": D(12174046), "pre_issue_shares": D(57282100),
         "post_issue_shares": D(57282100), "price_band_lower": D(665), "price_band_upper": D(700),
         "diluted_eps_fy26": D("8.88"), "lot_size": D(21), "credit_rating": "Crisil BBB+/Stable",
         "pat_fy26": D(50), "pat_fy25": D(70), "pat_fy24": D(68)}


def test_clause_headings_detected():
    nums = [c.number for c in build_clauses(PAGES)]
    assert nums == ["preamble", "1.1", "2.1", "2.2"]


def test_rule_located_with_threshold_and_heading():
    m = match_rule_windows(RULES["rating"], PAGES)
    assert m.page == 2 and m.threshold_found and m.clause == "2.1"


def test_threshold_absent_means_not_found():
    m = match_rule_windows(RULES["max_allotment"], PAGES)   # no "50 crore" anywhere
    assert m.page is None and not m.threshold_found


def test_percent_spellings():
    pages = {1: [("2.3 Free float", 0.99), ("Public free float of at least 10 per cent of post issue capital", 0.95)]}
    assert match_rule_windows(RULES["free_float"], pages).page == 1


def test_missing_policy_evidence_blocks_pass():
    c = compute(dict(TONBO))
    apply_proposal(c, D(595), D(25))
    index = {"document": {"doc_id": "policy"}, "matches": {
        "rating": {"page": 2, "lines": [2, 3], "clause": "2.1", "candidates": [], "conf": 0.97},
        "mcap": {"page": None}}}
    res = {t["test_id"]: t for t in evaluate(c, None, index)}
    assert res["t_rating"]["status"] == "PASS" and "p.2" in res["t_rating"]["policy_ref"]
    assert res["t_mcap"]["status"] == "MANUAL_REVIEW"                      # would PASS, but blocked
    assert "would be PASS" in res["t_mcap"]["explanation"]
    assert res["t_rating"]["evidence"]["status"] == "LOCATED"


SYN_LIMITS = {"limits": {  # synthetic figures, not the bank's
    "direct_cme": {"limit_cr": "1000", "current_cr": "100", "pct": "20", "base": "paidup_reserves", "base_cr": "5000", "weak_source": False},
    "single_scrip": {"limit_cr": "800", "current_cr": "0", "pct": "10", "base": "net_worth", "base_cr": "8000", "weak_source": True},
    "mainboard_total": {"limit_cr": "1200", "current_cr": "700", "pct": "15", "base": "net_worth", "base_cr": "8000", "weak_source": False},
}}


def _limits(app):
    c = compute(dict(TONBO))
    apply_proposal(c, D(app), D(25))
    return {t["test_id"]: t for t in evaluate(c, SYN_LIMITS)}


def test_limit_pass_conditional_and_fail():
    r = _limits(400)
    assert r["t_cme_limit"]["status"] == "PASS"               # 400 <= 900 available, confirmed source
    assert r["t_single_scrip"]["status"] == "CONDITIONAL"     # passes, but inputs from a prior note
    assert "Treasury" in r["t_single_scrip"]["explanation"]
    assert r["t_mainboard_total"]["status"] == "PASS"         # 400 <= 500
    assert _limits(600)["t_mainboard_total"]["status"] == "FAIL"   # 600 > 500 available


def test_thin_headroom_is_conditional():
    assert _limits(495)["t_mainboard_total"]["status"] == "CONDITIONAL"   # 5 Cr left < 2% of 1,200
