"""Round-2 point-in-time fundamentals: parsers for NSE result pages (old HTML, XBRL incl. undefined contexts)."""

from trader.audit.fundamentals import list_rows_fr, list_rows_if, parse_old_html, parse_xbrl, quarter_values

OLD = """<td class=tablehead>Description</td><td class=tablehead> Amount(Rs. in lakhs)</td>
<TR><TD class=t1>Net Sales/Income from Operations</TD><TD class=t0 nowrap>1,000.00</TD></TR>
<TR><TD class=t1>Net Profit (+) / Loss (-) for the period </TD><TD class=t0 nowrap>-25.50</TD></TR>
<TR><TD class=t1>Face Value (in Rs.)</TD><TD class=t0 nowrap>10</TD></TR>
<TR><TD class=t1>Paid-up Equity Share Capital</TD><TD class=t0 nowrap>200.00</TD></TR>
<TR><TD class=t1>Reserves excluding Revaluation Reserves</TD><TD class=t0 nowrap>0.00</TD></TR>
<TR><TD class=t1>Basic EPS after Extraordinary items (in Rs.)</TD><TD class=t0 nowrap>-1.27</TD></TR>
</table>"""


def test_old_html_units_and_lines():
    d = parse_old_html(OLD)
    assert d["unit"] == 1e5
    v = quarter_values("fr", "html", d)
    assert v["np"] == -25.5e5 and v["paidup"] == 200e5 and v["face"] == 10
    assert v["reserves"] is None  # 0.00 means "not reported this quarter"
    assert d["lines"]["Basic EPS after Extraordinary items (in Rs.)"] == -1.27  # per-share line not scaled


XB = """<xbrli:context id="D1"><xbrli:entity/><xbrli:period><xbrli:startDate>2024-07-01</xbrli:startDate>
<xbrli:endDate>2024-09-30</xbrli:endDate></xbrli:period></xbrli:context>
<xbrli:context id="YTD"><xbrli:entity/><xbrli:period><xbrli:startDate>2024-04-01</xbrli:startDate>
<xbrli:endDate>2024-09-30</xbrli:endDate></xbrli:period></xbrli:context>
<xbrli:context id="I1"><xbrli:entity/><xbrli:period><xbrli:instant>2024-09-30</xbrli:instant></xbrli:period></xbrli:context>
<xbrli:context id="SEG"><xbrli:entity/><xbrli:period><xbrli:startDate>2024-07-01</xbrli:startDate>
<xbrli:endDate>2024-09-30</xbrli:endDate></xbrli:period><xbrli:scenario>x</xbrli:scenario></xbrli:context>
<in-bse-fin:ProfitLossForPeriod contextRef="SEG" unitRef="INR" decimals="-5">1.00</in-bse-fin:ProfitLossForPeriod>
<in-bse-fin:ProfitLossForPeriod contextRef="YTD" unitRef="INR" decimals="-5">900.00</in-bse-fin:ProfitLossForPeriod>
<in-bse-fin:ProfitLossForPeriod contextRef="D1" unitRef="INR" decimals="-5">500.00</in-bse-fin:ProfitLossForPeriod>
<in-bse-fin:PaidUpValueOfEquityShareCapital contextRef="D1" unitRef="INR" decimals="-5">1000</in-bse-fin:PaidUpValueOfEquityShareCapital>
<in-bse-fin:FaceValueOfEquityShareCapital contextRef="D1" unitRef="INRPerShare" decimals="2">10</in-bse-fin:FaceValueOfEquityShareCapital>
<in-bse-fin:Equity contextRef="I1" unitRef="INR" decimals="-5">4000</in-bse-fin:Equity>
<in-bse-fin:BorrowingsCurrent contextRef="I1" unitRef="INR" decimals="-5">300</in-bse-fin:BorrowingsCurrent>
<in-bse-fin:BorrowingsNoncurrent contextRef="I1" unitRef="INR" decimals="-5">700</in-bse-fin:BorrowingsNoncurrent>
<in-bse-fin:Assets contextRef="I1" unitRef="INR" decimals="-5">9000</in-bse-fin:Assets>"""


def test_xbrl_quarter_not_ytd_not_segment():
    v = quarter_values("fr", "xbrl", parse_xbrl(XB, "2024-07-01", "2024-09-30"))
    assert v == {"np": 500.0, "paidup": 1000.0, "face": 10.0, "reserves": None, "equity": 4000.0, "debt": 1000.0,
                 "assets": 9000.0}


def test_xbrl_undefined_oned_context():
    t = '<in-bse-fin:ProfitLossForPeriod contextRef="OneD" unitRef="INR" decimals="-7">-5.00</in-bse-fin:ProfitLossForPeriod>'
    assert quarter_values("fr", "xbrl", parse_xbrl(t, "2018-04-01", "2018-06-30"))["np"] == -5.0


def test_list_rows():
    fr = list_rows_fr("X", [{"period": "Quarterly", "fromDate": "01-Jan-2013", "toDate": "31-Mar-2013",
                             "consolidated": "Non-Consolidated", "cumulative": "Non-cumulative", "bank": "N",
                             "broadCastDate": "15-May-2013 17:21:02", "seqNumber": "1", "xbrl": "https://x/-",
                             "resultDetailedDataLink": "https://x/a.html"}])
    assert fr[0][3:5] == ("2013-01-01", "2013-03-31") and fr[0][9] == "2013-05-15T17:21:02" and fr[0][11] == "html"
    if_ = list_rows_if("X", [{"type": "Integrated Filing- Financials", "qe_Date": "30-SEP-2026", "consolidated": "Standalone",
                              "broadcast_Date": "23-Oct-2026 20:19:37", "seq_Id": "9", "type_Sub": "Original",
                              "xbrl": "https://x/f.xml"}])
    assert if_[0][3:6] == ("2026-07-01", "2026-09-30", "Non-Consolidated") and if_[0][11] == "xbrl"


def test_quarter_start_june_quarter():
    from trader.audit.fundamentals import quarter_start
    assert [str(quarter_start(t).date()) for t in ("2025-06-30", "2025-09-30", "2025-12-31", "2026-03-31")] == \
        ["2025-04-01", "2025-07-01", "2025-10-01", "2026-01-01"]
