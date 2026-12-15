"""IPO Working (.xlsx) from a case dict.

Every calculated cell is a live Excel formula that references the Inputs sheet, and sits next to the
Python (Decimal) result plus a parity check, so a reviewer can see the spreadsheet and the engine agree.
"""
from __future__ import annotations

from decimal import Decimal
from io import BytesIO

from openpyxl import Workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

INK, SAFFRON, TEAL, CORAL, BLUE, GREY = "0E1A2B", "F59E0B", "0F9D8A", "E5484D", "2F6FDB", "F3F4F6"
STATUS_FILL = {"PASS": "D1FAE5", "FAIL": "FEE2E2", "CONDITIONAL": "FEF3C7", "MANUAL_REVIEW": "DBEAFE"}
HDR = Font(bold=True, color="FFFFFF")
HFILL = PatternFill("solid", fgColor=INK)
INPUT_FILL = PatternFill("solid", fgColor="FFF7E6")
THIN = Border(bottom=Side(style="thin", color="E5E7EB"))
FMT = {"INR_CR": '#,##0.00', "INR": '#,##0.00', "COUNT": '#,##0', "PCT": '0.00"%"', "X": '0.00"x"'}
TOL = "0.00001"


def _num(v):
    if v is None:
        return None
    try:
        return float(Decimal(str(v)))   # Excel stores IEEE doubles; Decimal used for the source value
    except Exception:
        return v


def _header(ws, row, cols):
    for i, c in enumerate(cols, 1):
        cell = ws.cell(row=row, column=i, value=c)
        cell.font, cell.fill = HDR, HFILL
        cell.alignment = Alignment(vertical="center", wrap_text=True)


def _title(ws, text, sub):
    ws["A1"] = text
    ws["A1"].font = Font(bold=True, size=14, color=INK)
    ws["A2"] = sub
    ws["A2"].font = Font(italic=True, color="6B7280")


def _widths(ws, widths):
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w


DATA_SHEETS = ("Inputs", "Compliance", "Exceptions", "Audit Trail", "Sources")   # no intended formulas here


def build_working(case: dict) -> bytes:
    from .safe import clean
    case = clean(case)
    wb = Workbook()
    fields = {f["field_id"]: f for f in case["fields"]}
    metrics = {m["metric_id"]: m for m in case["metrics"]}
    docs = {d["doc_id"]: d for d in case["documents"]}
    ref: dict[str, str] = {}

    # ------------------------------------------------------------------ Inputs
    ws = wb.active
    ws.title = "Inputs"
    _title(ws, f"{case['issuer']} — Inputs", "Extracted values with source and page. Orange rows are reviewer inputs. Formulas elsewhere reference column D.")
    _header(ws, 4, ["Field ID", "Field", "Period", "Value", "Unit", "Source document", "Page", "Source text", "Confidence", "Conflict", "Review"])
    r = 5
    for f in case["fields"]:
        c0 = f["citations"][0] if f["citations"] else {}
        val = _num(f["value"]) if f["unit"] not in ("TEXT", "DATE") else f["value"]
        if f.get("review") == "REJECTED":
            val = "REJECTED"   # reviewer rejected it: the engine excludes it, so must every formula
        elif val is None:
            val = "MISSING"   # never blank: Excel would read a blank as 0 and every dependent formula would look valid
        row = [f["field_id"], f["label"], f["period"], val, f["unit"], docs.get(c0.get("doc_id"), {}).get("name", ""),
               c0.get("page"), c0.get("snippet", "")[:180], f["confidence"], "YES" if f["conflict"] else "", f["review"]]
        for i, v in enumerate(row, 1):
            ws.cell(row=r, column=i, value=v).border = THIN
        if f["unit"] in FMT:
            ws.cell(row=r, column=4).number_format = FMT[f["unit"]]
        if f["conflict"]:
            ws.cell(row=r, column=10).fill = PatternFill("solid", fgColor=STATUS_FILL["FAIL"])
        ref[f["field_id"]] = f"Inputs!$D${r}"
        r += 1
    prop = case.get("proposal") or {}
    for key, label, unit in (("application_cr", "Proposed application amount", "INR_CR"),
                             ("oversubscription", "Expected QIB oversubscription (times)", "X")):
        row = [f"proposed_{key}", label, None, _num(prop.get(key)), unit, "Reviewer input", None, prop.get("note", ""), None, "", "INPUT"]
        for i, v in enumerate(row, 1):
            c = ws.cell(row=r, column=i, value=v)
            c.fill = INPUT_FILL
        ws.cell(row=r, column=4).number_format = FMT[unit]
        ref[f"proposed_{key}"] = f"Inputs!$D${r}"
        r += 1
    ws.freeze_panes = "C5"
    ws.auto_filter.ref = f"A4:K{r - 1}"
    _widths(ws, [26, 38, 16, 16, 9, 34, 6, 70, 11, 9, 10])

    R = lambda k: ref[k]

    # ------------------------------------------------------------------ IPO Working
    w = wb.create_sheet("IPO Working")
    _title(w, f"{case['issuer']} — IPO Working", "Column C = live Excel formula. Column D = Python (Decimal) engine. Column F = parity check.")
    _header(w, 4, ["Item", "Formula", "Excel", "Engine", "Unit", "Parity"])
    rows = [
        ("Offer & valuation", None, None, None),
        ("Total offer shares", "fresh issue + OFS", f"={R('fresh_issue_shares')}+{R('ofs_shares')}", "offer_shares", "COUNT"),
        ("Issue size @ upper band", "offer shares × upper ÷ 1 Cr", f"=C6*{R('price_band_upper')}/10^7", "issue_size_upper", "INR_CR"),
        ("Issue size @ lower band", "offer shares × lower ÷ 1 Cr", f"=C6*{R('price_band_lower')}/10^7", "issue_size_lower", "INR_CR"),
        ("Employee discount cost", "employee shares × discount ÷ 1 Cr", f"={R('employee_reservation_shares')}*{R('employee_discount')}/10^7", "employee_discount_cr", "INR_CR"),
        ("Issue size net of employee discount", "issue size @ upper − discount cost", "=C7-C9", "issue_size_net", "INR_CR"),
        ("Post-issue market cap @ upper", "post-issue shares × upper ÷ 1 Cr", f"={R('post_issue_shares')}*{R('price_band_upper')}/10^7", "mcap_upper", "INR_CR"),
        ("Post-issue market cap @ lower", "post-issue shares × lower ÷ 1 Cr", f"={R('post_issue_shares')}*{R('price_band_lower')}/10^7", "mcap_lower", "INR_CR"),
        ("P/E @ upper (FY26 diluted EPS)", "upper ÷ EPS", f"={R('price_band_upper')}/{R('diluted_eps_fy26')}", "pe_upper", "X"),
        ("P/E @ lower (FY26 diluted EPS)", "lower ÷ EPS", f"={R('price_band_lower')}/{R('diluted_eps_fy26')}", "pe_lower", "X"),
        ("Market cap / FY26 revenue", "mcap @ upper ÷ revenue", f"=C11/{R('revenue_fy26')}", "mcap_to_sales", "X"),
        ("Shares offered / post-issue capital", "offer ÷ post-issue shares", f"=C6/{R('post_issue_shares')}*100", "free_float_offer", "PCT"),
        ("Anchor book value", "anchor shares × upper ÷ 1 Cr", f"={R('anchor_shares')}*{R('price_band_upper')}/10^7", "anchor_value", "INR_CR"),
        ("Anchor share of offer", "anchor ÷ offer", f"={R('anchor_shares')}/C6*100", "anchor_pct_offer", "PCT"),
        ("Stop-loss per share (5%)", "upper × 5%", f"={R('price_band_upper')}*5%", "stop_loss_per_share", "INR"),
        ("Proposal", None, None, None),
        ("Proposed application", "reviewer input", f"={R('proposed_application_cr')}", None, "INR_CR"),
        ("Expected QIB oversubscription", "reviewer input", f"={R('proposed_oversubscription')}", None, "X"),
        ("Expected allotment", "application ÷ oversubscription", "=C21/C22", "expected_allotment_cr", "INR_CR"),
        ("Expected allotment (shares, whole lots)", "ROUNDDOWN(allot × 1 Cr ÷ upper ÷ lot) × lot",
         f"=ROUNDDOWN(C23*10^7/{R('price_band_upper')}/{R('lot_size')},0)*{R('lot_size')}", "expected_allotment_shares", "COUNT"),
        ("Expected holding of post-issue capital", "shares ÷ post-issue shares", f"=C24/{R('post_issue_shares')}*100", "expected_holding_pct", "PCT"),
    ]
    r = 5
    for item in rows:
        if item[1] is None:
            c = w.cell(row=r, column=1, value=item[0])
            c.font = Font(bold=True, color=INK)
            c.fill = PatternFill("solid", fgColor=GREY)
            r += 1
            continue
        label, formula_txt, xl, mid, unit = item
        w.cell(row=r, column=1, value=label)
        w.cell(row=r, column=2, value=formula_txt).font = Font(color="6B7280")
        w.cell(row=r, column=3, value=f'=IFERROR({xl[1:]},"input missing")').number_format = FMT.get(unit, "General")
        eng = metrics.get(mid, {}).get("value") if mid else None
        w.cell(row=r, column=4, value=_num(eng)).number_format = FMT.get(unit, "General")
        w.cell(row=r, column=5, value=unit)
        if mid is None:
            w.cell(row=r, column=6, value="input")
        else:
            # Engine values carry 6 dp, so the check is tight. Both sides blocked on a missing input also agrees.
            w.cell(row=r, column=6, value=f'=IF(ISNUMBER(C{r}),IF(ISNUMBER(D{r}),IF(ABS(C{r}-D{r})<={TOL},"✓ match","✗ check"),"✗ check"),'
                                          f'IF(ISNUMBER(D{r}),"✗ check","✓ blocked: input missing"))')
        r += 1
    assert w["A6"].value == "Total offer shares" and w["A21"].value == "Proposed application" and w["A25"].value.startswith("Expected holding"), "row map drifted"

    # allotment scenarios
    r += 1
    w.cell(row=r, column=1, value="Allotment scenarios (same application)").font = Font(bold=True, color=INK)
    r += 1
    _header(w, r, ["Oversubscription (x)", "Expected allotment (₹ Cr)", "Shares (whole lots)", "Holding %", "Within ₹50 Cr cap?"])
    for times in (10, 25, 50, 75, 100):
        r += 1
        w.cell(row=r, column=1, value=times)
        w.cell(row=r, column=2, value=f'=IFERROR($C$21/A{r},"input missing")').number_format = FMT["INR_CR"]
        w.cell(row=r, column=3, value=f'=IFERROR(ROUNDDOWN(B{r}*10^7/{R("price_band_upper")}/{R("lot_size")},0)*{R("lot_size")},"input missing")').number_format = FMT["COUNT"]
        w.cell(row=r, column=4, value=f'=IFERROR(C{r}/{R("post_issue_shares")}*100,"input missing")').number_format = FMT["PCT"]
        w.cell(row=r, column=5, value=f'=IF(ISNUMBER(B{r}),IF(B{r}<=50,"Yes","No — breach"),"input missing")')
    w.conditional_formatting.add(f"F5:F{r}", CellIsRule(operator="equal", formula=['"✗ check"'], fill=PatternFill("solid", fgColor=STATUS_FILL["FAIL"])))
    w.freeze_panes = "A5"
    _widths(w, [42, 44, 18, 18, 9, 12])

    # ------------------------------------------------------------------ Financials
    fs = wb.create_sheet("Financials")
    _title(fs, f"{case['issuer']} — Financials (₹ Cr, restated consolidated)", "Source: RHP summary statements (₹ million ÷ 10). Ratios are live formulas.")
    periods = [("q1", "Q1 FY27 (Jun-26)"), ("fy26", "FY26"), ("fy25", "FY25"), ("fy24", "FY24")]
    _header(fs, 4, ["Line item"] + [p[1] for p in periods] + ["Source"])
    lines = [("revenue", "Revenue from operations"), ("other_income", "Other income"), ("total_income", "Total income"),
             ("finance_costs", "Finance costs"), ("dep_amort", "Depreciation & amortisation"),
             ("pbt_pre_exceptional", "PBT before exceptional items"), ("pat", "PAT"), ("diluted_eps", "Diluted EPS (₹)"),
             ("total_equity", "Total equity (net worth)")]
    row_of = {}
    r = 5
    for key, label in lines:
        fs.cell(row=r, column=1, value=label)
        for j, (p, _) in enumerate(periods, 2):
            fid = f"{key}_{p}"
            if fid in ref:
                fs.cell(row=r, column=j, value=f"={ref[fid]}").number_format = FMT["INR"]
        c0 = ((fields.get(f"{key}_fy26") or {}).get("citations") or [{}])[0]
        fs.cell(row=r, column=6, value=f"RHP p.{c0.get('page', '?')}").font = Font(color="6B7280")
        row_of[key] = r
        r += 1
    r += 1
    fs.cell(row=r, column=1, value="Calculated").font = Font(bold=True, color=INK)
    r += 1
    L = get_column_letter
    calc_rows = [
        ("EBITDA", lambda c: f"=IFERROR({c}{row_of['pbt_pre_exceptional']}+{c}{row_of['finance_costs']}+{c}{row_of['dep_amort']}-{c}{row_of['other_income']},\"n/a\")", "INR", "ebitda"),
        ("EBITDA margin", lambda c: f"=IFERROR({c}{{ebitda}}/{c}{row_of['revenue']}*100,\"n/a\")", "PCT", "ebitda_margin"),
        ("PAT margin (on total income, RHP basis)", lambda c: f"=IFERROR({c}{row_of['pat']}/{c}{row_of['total_income']}*100,\"n/a\")", "PCT", "pat_margin"),
        ("PAT margin (on revenue, data-doc basis)", lambda c: f"=IFERROR({c}{row_of['pat']}/{c}{row_of['revenue']}*100,\"n/a\")", "PCT", "pat_margin_rev"),
    ]
    ebitda_row = r
    for label, fn, unit, mid in calc_rows:
        fs.cell(row=r, column=1, value=label)
        for j, (p, _) in enumerate(periods, 2):
            f = fn(L(j)).replace("{ebitda}", str(ebitda_row))
            fs.cell(row=r, column=j, value=f).number_format = FMT[unit]
        r += 1
    fs.cell(row=r, column=1, value="ROE (on average equity)")
    for j, (p, _) in enumerate(periods[1:3], 3):   # FY26, FY25 have a prior year
        cur, prev = L(j), L(j + 1)
        fs.cell(row=r, column=j, value=f'=IFERROR({cur}{row_of["pat"]}/(({cur}{row_of["total_equity"]}+{prev}{row_of["total_equity"]})/2)*100,"n/a")').number_format = FMT["PCT"]
    r += 2
    fs.cell(row=r, column=1, value="Engine parity (FY26)").font = Font(bold=True, color=INK)
    for k, (label, rr, mid) in enumerate([("EBITDA", ebitda_row, "ebitda_fy26"), ("EBITDA margin", ebitda_row + 1, "ebitda_margin_fy26"),
                                          ("PAT margin (TI)", ebitda_row + 2, "pat_margin_fy26"), ("ROE", ebitda_row + 4, "roe_fy26")]):
        rr2 = r + 1 + k
        fs.cell(row=rr2, column=1, value=label)
        fs.cell(row=rr2, column=2, value=f"=C{rr}").number_format = FMT["INR"]
        fs.cell(row=rr2, column=3, value=_num(metrics.get(mid, {}).get("value"))).number_format = FMT["INR"]
        fs.cell(row=rr2, column=4, value=f'=IF(AND(ISNUMBER(B{rr2}),ISNUMBER(C{rr2})),IF(ABS(B{rr2}-C{rr2})<={TOL},"✓ match","✗ check"),'
                                            f'IF(OR(ISNUMBER(B{rr2}),ISNUMBER(C{rr2})),"✗ check","✓ blocked: input missing"))')
    fs.freeze_panes = "B5"
    _widths(fs, [40, 18, 14, 14, 14, 12])

    # ------------------------------------------------------------------ Compliance
    cs = wb.create_sheet("Compliance")
    _title(cs, "Investment Policy & limit checks", "Statuses: PASS / FAIL / CONDITIONAL / MANUAL_REVIEW. Missing inputs block a conclusion.")
    _header(cs, 4, ["Rule", "Threshold", "Actual", "Status", "Explanation", "Policy reference", "Rule source", "Review"])
    for i, t in enumerate(case["compliance"], 5):
        for j, v in enumerate([t["rule"], t["threshold"], t["actual"], t["status"], t["explanation"], t["policy_ref"], t.get("basis"), t["review"]], 1):
            c = cs.cell(row=i, column=j, value=v)
            c.alignment = Alignment(wrap_text=True, vertical="top")
        cs.cell(row=i, column=4).fill = PatternFill("solid", fgColor=STATUS_FILL.get(t["status"], "FFFFFF"))
        cs.cell(row=i, column=4).font = Font(bold=True)
    _widths(cs, [36, 30, 28, 16, 50, 34, 34, 10])

    # ------------------------------------------------------------------ Exceptions
    es = wb.create_sheet("Exceptions")
    _title(es, "Exception report", "Missing, conflicting, low-confidence, definitional and calculation issues.")
    _header(es, 4, ["ID", "Severity", "Type", "Message", "Related", "Resolved"])
    for i, x in enumerate(case["exceptions"], 5):
        for j, v in enumerate([x["exception_id"], x["severity"], x["kind"], x["message"], ", ".join(x["related"]), "Yes" if x["resolved"] else "No"], 1):
            es.cell(row=i, column=j, value=v).alignment = Alignment(wrap_text=True, vertical="top")
        es.cell(row=i, column=2).fill = PatternFill("solid", fgColor={"HIGH": "FEE2E2", "MEDIUM": "FEF3C7"}.get(x["severity"], "F3F4F6"))
    _widths(es, [6, 10, 18, 90, 30, 9])

    # ------------------------------------------------------------------ Audit + Sources
    au = wb.create_sheet("Audit Trail")
    _title(au, "Audit trail", "Every system and reviewer action, with before/after values.")
    _header(au, 4, ["Event", "Timestamp (UTC)", "Actor", "Action", "Target", "Before", "After", "Note"])
    for i, a in enumerate(case["audit"], 5):
        for j, v in enumerate([a["event_id"], a["ts"], a["actor"], a["action"], a["target"], a.get("before"), a.get("after"), a.get("note")], 1):
            au.cell(row=i, column=j, value=v)
    _widths(au, [7, 30, 12, 14, 30, 16, 16, 50])

    so = wb.create_sheet("Sources")
    _title(so, "Source documents", "Rank follows the package source hierarchy (1 = RHP). SHA-256 proves which file version was used.")
    _header(so, 4, ["Doc ID", "File", "Type", "Rank", "Classification", "Pages", "Scanned pages", "SHA-256"])
    for i, d in enumerate(case["documents"], 5):
        for j, v in enumerate([d["doc_id"], d["name"], d["doc_type"], d["source_rank"], d["classification"], d["pages"],
                               len(d.get("scanned_pages", [])), d.get("sha256", "")], 1):
            so.cell(row=i, column=j, value=v)
    _widths(so, [36, 44, 18, 6, 14, 7, 9, 66])

    for sheet in wb.worksheets:
        sheet.sheet_view.showGridLines = False
        if sheet.title in DATA_SHEETS:   # text from PDFs/reviewers must never become a live formula
            for row in sheet.iter_rows():
                for cell in row:
                    if cell.data_type == "f":
                        cell.data_type = "s"
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
