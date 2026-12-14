"""Unit tests for number parsing, calculations and policy rules. No data package needed."""
from decimal import Decimal as D

from app.pipeline.calc import compute
from app.pipeline.case import apply_proposal
from app.pipeline.extract import same_value
from app.pipeline.numbers import parse_number
from app.policy.engine import evaluate, parse_rating

TONBO = {  # public RHP/NSE values
    "fresh_issue_shares": D(0), "ofs_shares": D(12174046), "pre_issue_shares": D(57282100),
    "post_issue_shares": D(57282100), "price_band_lower": D(665), "price_band_upper": D(700),
    "diluted_eps_fy26": D("8.88"), "lot_size": D(21), "employee_reservation_shares": D(14000),
    "employee_discount": D(65), "anchor_shares": D(3648013), "credit_rating": "Crisil BBB+/Stable",
    "revenue_fy26": D("362.648"), "pat_fy26": D("50.88"), "pat_fy25": D("72.757"), "pat_fy24": D("68.543"),
}


def test_parse_indian_numbers():
    assert parse_number("36,48,013") == D(3648013)
    assert parse_number("(177.37)") == D("-177.37")
    assert parse_number("Not applicable") == D(0)
    assert parse_number("[●]") is None


def test_text_compare_ignores_case():
    assert same_value("TONBO IMAGING INDIA LIMITED", "Tonbo Imaging India Limited")
    assert not same_value(D("700"), D("665"))


def test_valuation_matches_sample_working():
    c = compute(dict(TONBO))
    assert round(c.get("mcap_upper"), 2) == D("4009.75")
    assert round(c.get("issue_size_net"), 5) == D("852.09222")
    assert round(c.get("pe_upper"), 2) == D("78.83")
    assert round(c.get("free_float_offer"), 2) == D("21.25")
    assert c.get("stop_loss_per_share") == D("35.00")


def test_missing_input_blocks_metric():
    f = dict(TONBO)
    f["price_band_upper"] = None
    m = compute(f).metrics["mcap_upper"]
    assert m.value is None and "missing input" in m.exception


def test_policy_pass_and_blocked():
    c = compute(dict(TONBO))
    apply_proposal(c, D(595), D(25))
    res = {t["test_id"]: t for t in evaluate(c, internal=None)}
    assert res["t_rating"]["status"] == "PASS"
    assert res["t_max_allotment"]["status"] == "PASS"         # 595 / 25 = 23.80 <= 50
    assert res["t_max_holding"]["status"] == "PASS"
    assert res["t_single_scrip"]["status"] == "MANUAL_REVIEW"  # no internal limits -> blocked


def test_policy_fails_on_breach():
    c = compute(dict(TONBO))
    apply_proposal(c, D(595), D(5))                               # 119 Cr allotment > 50
    res = {t["test_id"]: t for t in evaluate(c, internal=None)}
    assert res["t_max_allotment"]["status"] == "FAIL"


def test_rating_parse_and_fail():
    assert parse_rating("Crisil BBB+/Stable") == ("BBB+", "Stable")
    f = dict(TONBO, credit_rating="Crisil BB/Stable")
    res = {t["test_id"]: t for t in evaluate(compute(f), None)}
    assert res["t_rating"]["status"] == "FAIL"


def test_indian_grouping():
    from app.export.word import indian
    assert indian(12174046) == "1,21,74,046"
    assert indian(57282100) == "5,72,82,100"
    assert indian(999) == "999"


def test_name_case():
    from app.export.word import name_case
    assert name_case("ANKIT KUMAR AND CECILIA D’SOUZA") == "Ankit Kumar and Cecilia D’Souza"
