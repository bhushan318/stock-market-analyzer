"""Audit: parsers, keyword rules, availability timing, market switch (pure functions)."""

import numpy as np
import pandas as pd

from trader.audit.data import decision_dates, is_promoter_buy, match_rules, parse_dividend, session_index
from trader.audit.fetch import parse_ban, parse_deals_api, parse_mto
from trader.audit.signals import _window_any, market_switch


def test_parse_mto():
    txt = ("Security Wise Delivery Position - Compulsory Rolling Settlement\n10,MTO,02012006,095149647,0000761\n"
           "Trade Date <02-JAN-2006>,Settlement Type <N>\nRecord Type,Sr No,Name of Security,Type,Quantity Traded,"
           "Deliverable Quantity(gross across client level),% of Deliverable Quantity to Traded Quantity\n"
           "20,1,ABB,EQ,25339,13853,54.67\n20,2,ACC,EQ,1037734,397208,38.28\n")
    r = parse_mto(txt, "2006-01-02")
    assert len(r) == 2 and r[0]["symbol"] == "ABB" and r[1]["deliv_pct"] == 38.28


def test_parse_ban():
    assert [x["symbol"] for x in parse_ban("Securities in Ban For Trade Date 03-JAN-2018: \n1,GMRINFRA\n2,HDIL\n", "d")] == \
        ["GMRINFRA", "HDIL"]


def test_parse_deals():
    d = [{"BD_DT_DATE": "01-JAN-2015", "BD_SYMBOL": "X", "BD_CLIENT_NAME": "C", "BD_BUY_SELL": "BUY", "BD_QTY_TRD": 10,
          "BD_TP_WATP": 9.5, "BD_REMARKS": "-"}]
    r = parse_deals_api(d, "bulk")
    assert r[0]["date"] == "2015-01-01" and r[0]["side"] == "BUY"


def test_dividend_parse():
    assert parse_dividend("Dividend - Rs 2.50 Per Share") == 2.5
    assert parse_dividend("Interim Dividend - Rs. - 3.0000 Per Share") == 3.0
    assert parse_dividend("Final Dividend - Rs 10 Per Share/Special Dividend - Rs 5 Per Share") == 15.0
    assert parse_dividend("Bonus 1:1") == 0.0
    assert parse_dividend("Face Value Split (Sub-Division) - From Rs 10/- Per Share To Rs 2/- Per Share") == 0.0


def test_veto_rules():
    assert "auditor_resign" in match_rules("Resignation of Statutory Auditors. M/s ABC have resigned as statutory auditor")
    assert "sebi_order" in match_rules("The Company has received an order passed by SEBI imposing a penalty")
    assert "pledge_increase" in match_rules("Disclosure regarding creation of pledge on promoter shares")
    assert "fraud" in match_rules("Allegation of fraud by the former CFO")
    assert match_rules("Disclosure under SEBI Takeover Regulations") == []
    assert match_rules("Outcome of Board Meeting - financial results") == []


def test_promoter_buy():
    assert is_promoter_buy("Acquisition of shares by promoter group from open market")
    assert not is_promoter_buy("Sale of shares by promoter")
    assert not is_promoter_buy("Release of pledge by promoter")


def test_announcement_timing():
    cal = pd.DatetimeIndex(["2020-01-01", "2020-01-02", "2020-01-03"])
    ts = pd.to_datetime(["2020-01-01 19:59", "2020-01-01 20:01", "2020-01-02 09:00"])
    assert list(session_index(cal, ts, 20)) == [0, 1, 1]   # after 20:00 -> next session's decision


def test_window_any():
    cal = pd.bdate_range("2020-01-01", periods=100)
    E = np.zeros((100, 1), bool)
    E[10, 0] = True
    idx = np.array([10, 40, 60])
    r = _window_any(E, cal, 60, idx)[:, 0]   # 60 calendar days ~ 42 sessions
    assert list(r) == [True, True, False]


def test_market_switch_hysteresis():
    n = pd.Series(np.r_[np.full(200, 100.0), np.full(10, 97.0), np.full(10, 99.0), np.full(10, 104.0)])
    sw = market_switch(n, ma=200, buffer=0.02)
    assert sw[199] and not sw[205] and not sw[215] and sw[-1]   # 99 is inside the buffer: stays off


def test_decision_dates_monthly():
    cal = pd.bdate_range("2020-01-01", "2020-03-31")
    d = decision_dates(cal)
    assert [cal[i].date().isoformat() for i in d] == ["2020-01-31", "2020-02-28", "2020-03-31"]


def test_fno_two_digit_year():
    from trader.fno import parse_contracts
    txt = ("INSTRUMENT,SYMBOL,EXPIRY_DT,STRIKE_PR,OPTION_TYP,OPEN,HIGH,LOW,CLOSE,SETTLE_PR,CONTRACTS,VAL_INLAKH,OPEN_INT,CHG_IN_OI,TIMESTAMP\n"
           "FUTSTK,ACC,31-May-12,0,XX,1,1,1,1250,1,10,1,5000,100,14-May-12\n")
    r = parse_contracts(txt)
    assert r[0][0] == "2012-05-14" and r[0][4] == "2012-05-31"


def test_dividend_sanity():
    from trader.audit.data import dividend_ok
    assert parse_dividend("Annual General Meeting/Dividend - Rs.0125 Per Share") == 0.125
    assert not dividend_ok(974.0, 12.2, 12.0, False)       # AURUM data error
    assert dividend_ok(2.0, 100.0, 99.0, False)              # ordinary
    assert dividend_ok(360.0, 1600.0, 1250.0, False)         # big special, price dropped -> real
    assert not dividend_ok(30.0, 100.0, 99.0, False)         # big but no drop -> data error
    assert not dividend_ok(500.0, 660.0, 165.0, True)        # treated as split already
