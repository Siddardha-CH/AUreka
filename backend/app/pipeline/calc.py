"""Deterministic calculations. Python Decimal only; every metric records formula and inputs.

Displayed values are rounded by the caller; values here stay unrounded (package rule).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, getcontext

from .numbers import RUPEES_TO_CRORE

getcontext().prec = 34


@dataclass
class Metric:
    metric_id: str
    label: str
    value: Decimal | None
    unit: str
    formula: str
    inputs: list[str]
    period: str | None = None
    exception: str | None = None   # e.g. division by zero, negative denominator, missing input


@dataclass
class Calc:
    fields: dict[str, Decimal | str | None]
    metrics: dict[str, Metric] = field(default_factory=dict)

    def get(self, key: str):
        if key in self.metrics:
            return self.metrics[key].value
        return self.fields.get(key)

    def add(self, metric_id, label, unit, formula, inputs, fn, period=None) -> Metric:
        vals = [self.get(i) for i in inputs]
        missing = [i for i, v in zip(inputs, vals) if v is None or not isinstance(v, Decimal)]
        if missing:
            m = Metric(metric_id, label, None, unit, formula, inputs, period, f"missing input: {', '.join(missing)}")
        else:
            try:
                m = Metric(metric_id, label, fn(*vals), unit, formula, inputs, period)
            except ZeroDivisionError:
                m = Metric(metric_id, label, None, unit, formula, inputs, period, "division by zero")
            except ValueError as e:
                m = Metric(metric_id, label, None, unit, formula, inputs, period, str(e))
        self.metrics[metric_id] = m
        return m


def _div(a: Decimal, b: Decimal) -> Decimal:
    if b == 0:
        raise ZeroDivisionError
    return a / b


def _pos_div(a: Decimal, b: Decimal) -> Decimal:
    if b <= 0:
        raise ValueError("negative or zero denominator")
    return a / b


PCT = Decimal(100)
FY = ["fy26", "fy25", "fy24"]


def compute(fields: dict[str, Decimal | str | None]) -> Calc:
    c = Calc(fields)
    cr = RUPEES_TO_CRORE

    # Offer size and valuation
    c.add("offer_shares", "Total offer shares", "COUNT", "fresh issue shares + OFS shares",
          ["fresh_issue_shares", "ofs_shares"], lambda f, o: f + o)
    c.add("post_issue_shares_calc", "Post-issue shares (check)", "COUNT", "pre-issue shares + fresh issue shares",
          ["pre_issue_shares", "fresh_issue_shares"], lambda p, f: p + f)
    for band in ("upper", "lower"):
        c.add(f"issue_size_{band}", f"Issue size @ {band} band", "INR_CR",
              f"offer shares × {band} price ÷ 1,00,00,000", ["offer_shares", f"price_band_{band}"],
              lambda s, p: s * p / cr)
        c.add(f"mcap_{band}", f"Post-issue market cap @ {band} band", "INR_CR",
              f"post-issue shares × {band} price ÷ 1,00,00,000", ["post_issue_shares", f"price_band_{band}"],
              lambda s, p: s * p / cr)
        c.add(f"pe_{band}", f"P/E @ {band} band (FY26 diluted EPS)", "X",
              f"{band} price ÷ FY26 diluted EPS", [f"price_band_{band}", "diluted_eps_fy26"], _pos_div)
    c.add("employee_discount_cr", "Employee discount cost", "INR_CR",
          "employee reservation shares × discount ÷ 1,00,00,000", ["employee_reservation_shares", "employee_discount"],
          lambda s, d: s * d / cr)
    c.add("issue_size_net", "Issue size @ upper band net of employee discount", "INR_CR",
          "issue size @ upper − employee discount cost", ["issue_size_upper", "employee_discount_cr"], lambda a, b: a - b)
    c.add("anchor_value", "Anchor book value", "INR_CR", "anchor shares × upper price ÷ 1,00,00,000",
          ["anchor_shares", "price_band_upper"], lambda s, p: s * p / cr)
    c.add("anchor_pct_offer", "Anchor share of offer", "PCT", "anchor shares ÷ offer shares × 100",
          ["anchor_shares", "offer_shares"], lambda a, o: _div(a, o) * PCT)
    c.add("free_float_offer", "Shares offered as % of post-issue capital", "PCT",
          "offer shares ÷ post-issue shares × 100", ["offer_shares", "post_issue_shares"], lambda o, p: _div(o, p) * PCT)
    c.add("mcap_to_sales", "Market cap / FY26 revenue", "X", "market cap @ upper ÷ FY26 revenue",
          ["mcap_upper", "revenue_fy26"], _pos_div)
    c.add("stop_loss_per_share", "Stop-loss per share (5% of issue price)", "INR", "upper price × 5%",
          ["price_band_upper"], lambda p: p * Decimal("0.05"))

    # Financial ratios per fiscal year
    for y in ["q1"] + FY:
        c.add(f"ebitda_{y}", f"EBITDA {y.upper()}", "INR_CR",
              "PBT before exceptional + finance costs + D&A − other income",
              [f"pbt_pre_exceptional_{y}", f"finance_costs_{y}", f"dep_amort_{y}", f"other_income_{y}"],
              lambda p, f, d, o: p + f + d - o, period=y.upper())
        c.add(f"ebitda_margin_{y}", f"EBITDA margin {y.upper()}", "PCT", "EBITDA ÷ revenue × 100",
              [f"ebitda_{y}", f"revenue_{y}"], lambda e, r: _pos_div(e, r) * PCT, period=y.upper())
        c.add(f"pat_margin_{y}", f"PAT margin {y.upper()} (RHP basis: on total income)", "PCT",
              "PAT ÷ total income × 100", [f"pat_{y}", f"total_income_{y}"],
              lambda p, t: _pos_div(p, t) * PCT, period=y.upper())
        c.add(f"pat_margin_rev_{y}", f"PAT margin {y.upper()} (data-doc basis: on revenue)", "PCT",
              "PAT ÷ revenue × 100", [f"pat_{y}", f"revenue_{y}"],
              lambda p, r: _pos_div(p, r) * PCT, period=y.upper())
    for y, prev in (("fy26", "fy25"), ("fy25", "fy24")):
        c.add(f"roe_{y}", f"ROE {y.upper()} (average equity)", "PCT",
              "PAT ÷ ((equity this year + equity last year) ÷ 2) × 100",
              [f"pat_{y}", f"total_equity_{y}", f"total_equity_{prev}"],
              lambda p, e1, e0: _pos_div(p, (e1 + e0) / 2) * PCT, period=y.upper())
    c.add("revenue_cagr_fy24_26", "Revenue CAGR FY24–FY26", "PCT", "(FY26 ÷ FY24)^(1/2) − 1",
          ["revenue_fy26", "revenue_fy24"], lambda a, b: ((_pos_div(a, b)) ** Decimal("0.5") - 1) * PCT)
    c.add("profitable_years", "Profitable fiscal years (of last 3)", "COUNT", "count of FY24–FY26 with PAT > 0",
          ["pat_fy26", "pat_fy25", "pat_fy24"], lambda *p: Decimal(sum(1 for x in p if x > 0)))
    return c
