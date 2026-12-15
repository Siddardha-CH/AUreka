"""Draft IC Note (.docx) from a case dict, following the structure of the bank's sample note.

Every number carries a source column or citation. Narrative and the recommendation are left for the
reviewer: the system drafts facts, a human decides.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal
from io import BytesIO

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

INK = RGBColor(0x0E, 0x1A, 0x2B)
GREY = RGBColor(0x6B, 0x72, 0x80)
STATUS_HEX = {"PASS": "D1FAE5", "FAIL": "FEE2E2", "CONDITIONAL": "FEF3C7", "MANUAL_REVIEW": "DBEAFE"}


def indian(n) -> str:
    """12174046 -> 1,21,74,046 (Indian digit grouping, as used in the bank's notes)."""
    if n is None or n == "":
        return "—"
    try:
        s = str(int(Decimal(str(n))))
    except Exception:
        return str(n)
    neg = s.startswith("-")
    s = s.lstrip("-")
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return ("-" if neg else "") + s


def name_case(s: str) -> str:
    """'CECILIA D’SOUZA AND ANKIT KUMAR' -> 'Cecilia D’Souza and Ankit Kumar'."""
    import re
    words = []
    for w in s.split():
        words.append("and" if w.lower() == "and" else w[:1].upper() + w[1:].lower())
    out = " ".join(words)
    return re.sub(r"([’'])([a-z])", lambda m: m.group(1) + m.group(2).upper(), out)


def d2(v, places=2) -> str:
    if v is None:
        return "—"
    q = Decimal(str(v)).quantize(Decimal(1).scaleb(-places))
    return f"({abs(q):,})" if q < 0 else f"{q:,}"


def _shade(cell, hex_color):
    tc = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_color)
    tc.append(shd)


def _table(doc, header, rows, widths=None, status_col=None):
    t = doc.add_table(rows=1 if header else 0, cols=len(header) if header else len(rows[0]))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(header or []):
        c = t.rows[0].cells[i]
        c.text = ""
        run = c.paragraphs[0].add_run(h)
        run.bold, run.font.size, run.font.color.rgb = True, Pt(9), RGBColor(0xFF, 0xFF, 0xFF)
        _shade(c, "0E1A2B")
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            run = cells[i].paragraphs[0].add_run("" if v is None else str(v))
            run.font.size = Pt(9)
            if header and i == len(row) - 1 and header[-1] == "Source":
                run.font.color.rgb = GREY
                run.font.size = Pt(8)
            if status_col is not None and i == status_col:
                run.bold = True
                _shade(cells[i], STATUS_HEX.get(str(v), "FFFFFF"))
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    return t


def _h(doc, text):
    p = doc.add_paragraph()
    r = p.add_run(text.upper())
    r.bold, r.font.size, r.font.color.rgb = True, Pt(11), INK
    p.paragraph_format.space_before = Pt(10)
    return p


def _note(doc, text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.italic, r.font.size, r.font.color.rgb = True, Pt(9), GREY


def build_ic_note(case: dict, note_date: date | None = None) -> bytes:
    from .safe import clean
    case = clean(case)
    F = {f["field_id"]: f for f in case["fields"]}
    M = {m["metric_id"]: m for m in case["metrics"]}
    D = {d["doc_id"]: d for d in case["documents"]}
    def v(k):
        f = F.get(k)
        if f is not None:
            return None if f.get("review") == "REJECTED" else f.get("value")   # rejected values never reach the note
        return (M.get(k) or {}).get("value")

    def t(k):
        x = v(k)
        return "—" if x is None or x == "" else x

    def src(*keys):
        out = []
        for k in keys:
            f = F.get(k)
            if f and f["citations"]:
                c = f["citations"][0]
                name = D.get(c["doc_id"], {}).get("name", "").rsplit(".", 1)[0]
                short = {"RHP": "RHP", "EXCHANGE_FILING": "NSE", "ANCHOR_FILING": "Anchor letter"}.get(
                    D.get(c["doc_id"], {}).get("doc_type"), name[:24])
                label = f"{short} p.{c['page']}"
                if label not in out:
                    out.append(label)
            elif k in M:
                out.append("calc: " + M[k]["formula"])
        return "; ".join(out)

    doc = Document()
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(10)

    p = doc.add_paragraph()
    r = p.add_run("DRAFT — DECISION SUPPORT ONLY. Generated by OfferLedger. Every figure cites its source; "
                  "all facts, calculations and compliance results require reviewer validation.")
    r.bold, r.font.size, r.font.color.rgb = True, Pt(8), RGBColor(0xB4, 0x53, 0x09)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER

    _table(doc, [], [
        ("Date", (note_date or date.today()).strftime("%d %B %Y")),
        ("To", "Investment Committee"),
        ("From", "Treasury Front Office"),
        ("Subject", f"Approval for investment in IPO of {case['issuer']}"),
    ], widths=[4, 12])

    _h(doc, "Issue details")
    offer = v("offer_shares")
    issue_rows = [
        ("Issuer", f"{case['issuer']} ({t('symbol')})", src("issuer_name", "symbol")),
        ("Promoters", name_case(t("promoters")), src("promoters")),
        ("Present issue",
         f"Fresh issue: {'NIL' if Decimal(str(v('fresh_issue_shares') or 0)) == 0 else indian(v('fresh_issue_shares'))}. "
         f"OFS of up to {indian(v('ofs_shares'))} equity shares of face value ₹{t('face_value')} each. "
         f"Total issue size ₹{d2(v('issue_size_upper'))} Cr at the upper band "
         f"(₹{d2(v('issue_size_net'))} Cr net of employee discount).",
         src("fresh_issue_shares", "ofs_shares", "face_value")),
        ("Price band / lot", f"₹{t('price_band_lower')} – ₹{t('price_band_upper')} per share; bid lot {t('lot_size')} shares",
         src("price_band_lower", "lot_size")),
        ("Employee reservation", f"{indian(v('employee_reservation_shares'))} shares at ₹{t('employee_discount')} discount",
         src("employee_reservation_shares")),
        ("EPS & P/E", f"FY26 diluted EPS ₹{t('diluted_eps_fy26')}; P/E {d2(v('pe_upper'))}x (upper) / {d2(v('pe_lower'))}x (lower)",
         src("diluted_eps_fy26")),
        ("Issue open / close", f"{t('issue_open')} – {t('issue_close')}", src("issue_open")),
        ("Book running lead managers", v("brlms"), src("brlms")),
        ("Registrar", v("registrar"), src("registrar")),
        ("Credit rating", v("credit_rating"), src("credit_rating")),
    ]
    _table(doc, ["Particulars", "Details", "Source"], issue_rows, widths=[3.8, 8.4, 3.8])

    _h(doc, "Executive summary")
    es = case.get("executive_summary") or {}
    if es.get("sections"):
        _note(doc, ("AI draft" if es.get("mode") == "ai" else "Extract") + f": {es.get('note', '')} "
                   "Reviewer to validate before submission.")
        for sec in es["sections"]:
            if not sec["sentences"]:
                continue
            p = doc.add_paragraph()
            r = p.add_run(sec["title"])
            r.bold, r.font.color.rgb = True, INK
            for sent in sec["sentences"]:
                bp = doc.add_paragraph(style="List Bullet")
                bp.add_run(sent["text"] + " ")
                c = bp.add_run(f"[RHP p.{sent['page']}]")
                c.font.size, c.font.color.rgb = Pt(8), GREY
    else:
        _note(doc, "[Reviewer to complete] Business overview, promoters, strengths and strategy "
                   "(RHP: 'Our Business', 'Our Promoters').")

    _h(doc, "Key financial numbers (₹ crore, restated consolidated)")
    per = [("q1", "Q1 FY27*"), ("fy26", "FY26"), ("fy25", "FY25"), ("fy24", "FY24")]
    def rowf(label, key, pct=False):
        vals = []
        for p, _ in per:
            x = v(f"{key}_{p}")
            vals.append("—" if x is None else (d2(x) + ("%" if pct else "")))
        return (label, *vals)
    fin = [rowf("Revenue from operations", "revenue"), rowf("PAT", "pat"), rowf("EBITDA", "ebitda"),
           rowf("EBITDA margin", "ebitda_margin", True), rowf("PAT margin (on total income)", "pat_margin", True),
           rowf("ROE (average equity)", "roe", True), rowf("Total equity", "total_equity"), rowf("Diluted EPS (₹)", "diluted_eps")]
    _table(doc, ["Particulars"] + [p[1] for p in per], fin)
    _note(doc, f"*Q1 FY27 = three months to 30 June 2026, not annualised. Source: {src('revenue_fy26', 'total_equity_fy26')}. "
               "EBITDA = PBT before exceptional items + finance costs + D&A − other income.")

    _h(doc, "Valuation and anchor book")
    _table(doc, ["Metric", "Value", "Source"], [
        ("Post-issue market cap (upper / lower)", f"₹{d2(v('mcap_upper'))} Cr / ₹{d2(v('mcap_lower'))} Cr", src("post_issue_shares")),
        ("Market cap / FY26 revenue", f"{d2(v('mcap_to_sales'))}x", "calc"),
        ("Post-issue shares", indian(v("post_issue_shares")), src("post_issue_shares")),
        ("Anchor allocation", f"{indian(v('anchor_shares'))} shares, ₹{d2(v('anchor_value'))} Cr ({d2(v('anchor_pct_offer'))}% of offer)",
         src("anchor_shares")),
    ])

    _h(doc, "Proposal")
    prop = case.get("proposal") or {}
    _table(doc, ["Particulars", "Value"], [
        ("Present investment proposal", f"₹{d2(prop.get('application_cr'))} Cr (reviewer input)"),
        ("Expected QIB oversubscription", f"{d2(prop.get('oversubscription'), 0)}x (reviewer input)"),
        ("Expected allotment", f"₹{d2(v('expected_allotment_cr'))} Cr ≈ {indian(v('expected_allotment_shares') or 0)} shares (whole lots)"),
        ("Expected holding of post-issue capital", f"{d2(v('expected_holding_pct'))}%"),
        ("Stop-loss per share (5% of issue price)", f"₹{d2(v('stop_loss_per_share'))}"),
    ])

    _h(doc, "Investment Policy guidelines and limits")
    _table(doc, ["Particulars", "Policy guideline", "Actual", "Status", "Source"],
           [(t["rule"], t["threshold"], t["actual"], t["status"],
             f"Rule: {t.get('basis') or 'not stated'}. Evidence: {t['policy_ref']}") for t in case["compliance"]],
           widths=[3.2, 3, 3.4, 2.4, 4.2], status_col=3)
    fails = [t["rule"] for t in case["compliance"] if t["status"] == "FAIL"]
    pending = [t["rule"] for t in case["compliance"] if t["status"] == "MANUAL_REVIEW"]
    p = doc.add_paragraph()
    p.add_run("Deviation: ").bold = True
    p.add_run("; ".join(fails) if fails else "No deviation identified by automated checks.")
    if pending:
        p = doc.add_paragraph()
        p.add_run("Pending reviewer confirmation: ").bold = True
        p.add_run("; ".join(pending) + ".")

    if case["exceptions"]:
        _h(doc, "Exceptions")
        _table(doc, ["Severity", "Type", "Detail"], [(x["severity"], x["kind"], x["message"]) for x in case["exceptions"]],
               widths=[2.2, 3.6, 10.2])

    _h(doc, "Recommendation")
    _note(doc, "[To be written by the reviewer.] OfferLedger does not generate an investment recommendation.")

    _h(doc, "Approvals")
    _table(doc, ["Role", "Name", "Signature", "Date"], [("Proposed by", "", "", ""), ("Checked by", "", "", ""),
                                                        ("Approved by", "", "", "")])

    doc.add_page_break()
    _h(doc, "Annexure: sources and citations")
    _table(doc, ["Document", "Type", "Rank", "Pages", "SHA-256 (first 12)"],
           [(d["name"], d["doc_type"], d["source_rank"], d["pages"], (d.get("sha256") or "")[:12]) for d in case["documents"]])
    doc.add_paragraph()
    cites = []
    for f in case["fields"]:
        if f["citations"] and f["period"] in (None, "FY26"):
            c = f["citations"][0]
            cites.append((f["label"], f["value"], f"{D.get(c['doc_id'], {}).get('name', c['doc_id'])} p.{c['page']}",
                          c["snippet"][:90]))
    _table(doc, ["Field", "Value", "Source", "Source text"], cites)

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
