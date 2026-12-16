"""SIP tracker (sipwatch/): parsing, XIRR, FIFO tax lots, harvest plan, every alert rule, the no-market-exit guarantee,
weekly summary formatting, alert de-duplication and disk-check parsing."""

from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
import pytest

from sipwatch import alerts as A, calc, disk as D, holdings as H, jobs as J, reports as R, sources as S, store

# ---------------------------------------------------------------- AMFI NAV parsing

DAILY_8 = """Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Plan;Option;Net Asset Value;Date

Open Ended Schemes(Other Scheme - Index Funds)

Motilal Oswal Mutual Fund

147625;INF247L01957;-;Motilal Oswal Nifty 500 Index Fund;Direct Plan;Growth;28.0301;27-Nov-2026
152106;INF247L01BU1;-;Motilal Oswal Nifty 500 ETF;;;24.5296;27-Nov-2026
999999;INF000000000;-;Broken Fund;Direct Plan;Growth;N.A.;27-Nov-2026
"""
DAILY_6 = """Scheme Code;ISIN Div Payout/ ISIN Growth;ISIN Div Reinvestment;Scheme Name;Net Asset Value;Date
Axis Mutual Fund
152731;INF846K019W9;-;Axis Nifty 500 Index Fund - Direct Plan - Growth;10.5401;27-Nov-2026
"""
HIST = """Scheme Code;NAV Name;Plan;Option;ISIN Div Payout/ISIN Growth;ISIN Div Reinvestment;Net Asset Value;Date

147625;Motilal Oswal Nifty 500 Index Fund - Direct Plan;Direct Plan;Growth;INF247L01957;;28.1935;20-Nov-2026
147625;Motilal Oswal Nifty 500 Index Fund - Direct Plan;Direct Plan;Growth;INF247L01957;;27.7949;23-Nov-2026
"""


def test_parse_amfi_all_layouts():
    a = S.parse_amfi(DAILY_8)
    assert [(r["code"], r["nav"], r["date"]) for r in a] == [(147625, 28.0301, "2026-11-27"), (152106, 24.5296, "2026-11-27")]
    assert a[0]["isin"] == "INF247L01957" and a[0]["plan"] == "Direct Plan" and a[0]["name"].startswith("Motilal")
    b = S.parse_amfi(DAILY_6)
    assert b[0]["code"] == 152731 and b[0]["nav"] == 10.5401 and b[0]["isin"] == "INF846K019W9"
    c = S.parse_amfi(HIST)
    assert [r["date"] for r in c] == ["2026-11-20", "2026-11-23"] and c[1]["nav"] == 27.7949 and c[0]["isin"] == "INF247L01957"


def test_parse_tri_rows():
    rows = [{"Date": "27 Nov 2026", "TotalReturnsIndex": "36,512.40"}, {"Date": "bad", "TotalReturnsIndex": "1"}]
    assert S.parse_tri(rows, "NIFTY 500") == [("NIFTY 500", "2026-11-27", 36512.4)]


# ---------------------------------------------------------------- CSV and CAS parsing

def test_parse_csv_checks_rows_and_redemptions():
    lines = ["date,amount,units,nav,type", "05-12-2026,100000,3566.2,28.04,", "2027-01-05,1,00,0,", ]
    with pytest.raises(ValueError, match="row 3"):
        H.parse_csv(lines)
    ok = H.parse_csv(["Date,Amount,Units,NAV,Type", "05-Dec-2026,\"1,00,000.00\",3566.209,28.04,SIP Purchase",
                      "10-Mar-2028,35000,1000,35.00,Redemption"], default_code=147625)
    assert ok[0]["units"] == pytest.approx(3566.209) and ok[0]["amount"] == 100000 and ok[0]["code"] == 147625
    assert ok[1]["units"] == -1000 and ok[1]["kind"] == "redemption"
    with pytest.raises(ValueError, match="units x NAV"):
        H.parse_csv(["date,amount,units,nav", "2026-12-05,100000,1000,28.04"])
    with pytest.raises(ValueError, match="needs columns"):
        H.parse_csv(["date,amount,nav", "2026-12-05,1,1"])


CAS = """Consolidated Account Statement 01-Apr-2026 To 30-Nov-2026
Folio No: 1234567 / 89 PAN: XXXXX0000X
MOAAAA-Motilal Oswal Nifty 500 Index Fund - Direct Plan Growth - ISIN: INF247L01957(Advisor: DIRECT) Registrar : CAMS
Opening Unit Balance: 0.000
05-Dec-2026 Purchase - Systematic Investment 99,995.00 3,566.155 28.0400 3,566.155
05-Dec-2026 *** Stamp Duty *** 5.00
05-Jan-2027 Purchase - Systematic Investment 99,995.00 3,400.000 29.4103 6,966.155
10-Mar-2028 Redemption (35,000.00) (1,000.000) 35.0000 5,966.155
Closing Unit Balance: 5,966.155 NAV on 31-Mar-2028: INR 35.10
Folio No: 7654321 PAN: XXXXX0000X
XYZ-Some Other Fund - Direct Growth - ISIN: INF999X01234(Advisor: DIRECT) Registrar : KFINTECH
05-Dec-2026 Purchase 5,000.00 100.000 50.0000 100.000
"""


def test_parse_cas_text_filters_isin_and_signs():
    tx = H.parse_cas_text(CAS, {"INF247L01957"})
    assert len(tx) == 3
    assert tx[0] == {**tx[0], "date": "2026-12-05", "amount": 99995.0, "units": 3566.155, "nav": 28.04, "kind": "purchase"}
    assert tx[2]["units"] == -1000.0 and tx[2]["amount"] == 35000.0 and tx[2]["kind"] == "redemption"
    assert len(H.parse_cas_text(CAS)) == 4                     # no filter: the other fund too


# ---------------------------------------------------------------- XIRR, FIFO, harvest

def test_xirr_known_values():
    assert calc.xirr([(date(2025, 1, 1), -1000), (date(2026, 1, 1), 1100)]) == pytest.approx(0.10, abs=1e-6)
    flows = [(date(2025, m, 1), -1000) for m in range(1, 13)] + [(date(2026, 1, 1), 12000)]
    assert calc.xirr(flows) == pytest.approx(0.0, abs=1e-6)
    r = calc.xirr([(date(2025, 1, 1), -1000), (date(2025, 7, 2), -1000), (date(2026, 1, 1), 1900)])
    assert r < 0 and calc.xirr([(date(2025, 1, 1), -1000)]) is None


def test_fifo_lots_terms_and_fy():
    tx = [{"date": "2025-01-05", "units": 100, "amount": 1000, "nav": 10},
          {"date": "2025-06-05", "units": 100, "amount": 1500, "nav": 15},
          {"date": "2026-03-20", "units": -150, "amount": 3000, "nav": 20}]
    lots, real = calc.fifo(tx)
    assert [(l.date, l.units) for l in lots] == [(date(2025, 6, 5), 50)]
    assert [(r["units"], r["term"], round(r["gain"])) for r in real] == [(100, "LT", 1000), (50, "ST", 250)]
    assert calc.fy_of(date(2026, 3, 20)) == 2025 and calc.realised_lt_in_fy(real, 2025) == pytest.approx(1000)
    with pytest.raises(ValueError):
        calc.fifo(tx + [{"date": "2026-04-01", "units": -999, "amount": 1, "nav": 20}])


def test_harvest_plan_caps_gain_and_skips_young_lots():
    lots = [calc.Lot(date(2024, 1, 5), 1000, 20.0), calc.Lot(date(2024, 6, 5), 1000, 25.0), calc.Lot(date(2026, 1, 5), 1000, 40.0)]
    p = calc.harvest_plan(lots, 50.0, date(2026, 3, 10), 40000)
    assert p["gain"] <= 40000 and p["gain"] > 39900
    assert p["rows"][0]["units"] == 1000 and p["rows"][1]["units"] == pytest.approx(400.0)     # 30k + 10k
    assert all(r["bought"] != date(2026, 1, 5) for r in p["rows"])
    assert calc.harvest_plan(lots, 50.0, date(2026, 3, 10), 0)["rows"] == []
    msg = R.harvest_message(p, 50.0, date(2026, 3, 10), 40000, "Fund X", "1% within 15 days")
    assert "FOR YOUR APPROVAL" in msg and "nothing is executed automatically" in msg


def test_switch_cost_and_drift():
    lots = [calc.Lot(date(2024, 1, 1), 1000, 20.0), calc.Lot(date(2026, 3, 1), 100, 40.0)]
    c = calc.switch_cost(lots, 50.0, date(2026, 3, 10), 0.01, 15, {"stcg": 0.2, "ltcg": 0.125, "lt_days": 365}, 125000)
    assert c["exit_load"] == pytest.approx(50.0) and c["tax"] == pytest.approx(200.0)
    assert calc.drift({"a": 100}, {"a": 1.0}) == []
    assert calc.drift({"a": 70, "b": 30}, {"a": 0.8, "b": 0.2}) == [("a", 0.7, 0.8), ("b", 0.3, 0.2)]


# ---------------------------------------------------------------- alert rules

def test_stale_and_fetch_and_facts_and_jobs():
    assert A.stale("NAV", date(2026, 11, 27), date(2026, 11, 30)) == []          # Fri value seen on Mon
    assert A.stale("NAV", date(2026, 11, 24), date(2026, 11, 30))[0].kind == "data"
    assert A.stale("NAV", None, date(2026, 11, 30))[0].key == "stale:NAV"
    assert A.fetch_failed("AMFI", "") == [] and A.fetch_failed("AMFI", "timeout")[0].kind == "data"
    assert A.facts_old(date(2026, 11, 1), date(2026, 11, 30)) == [] and A.facts_old(date(2026, 9, 1), date(2026, 11, 30))
    now = datetime(2026, 11, 30, 9)
    assert A.job_missed("daily", now - timedelta(hours=10), now, 26) == []
    assert A.job_missed("daily", now - timedelta(hours=30), now, 26)[0].kind == "job"
    # never run yet: not late until max_hours after the tracker started (the weekly job waits for its first Saturday)
    assert A.job_missed("weekly", None, now, 192, since=now - timedelta(days=2)) == []
    assert A.job_missed("weekly", None, now, 192, since=now - timedelta(days=9))[0].kind == "job"


def test_disk_rule():
    al = A.disk([{"path": "/a", "exists": False}, {"path": "/b", "exists": True, "read_only": True},
                 {"path": "/c", "exists": True, "writable": False}, {"path": "/d", "exists": True, "free_share": 0.05},
                 {"path": "/e", "exists": True, "free_share": 0.5, "io_errors": 3, "io_last": "I/O error, dev sda"},
                 {"path": "/f", "exists": True, "writable": True, "free_share": 0.5}])
    assert [a.key for a in al] == ["disk:missing:/a", "disk:ro:/b", "disk:ro:/c", "disk:full:/d", "disk:io:/e"]


def test_sip_missing_rule():
    exp = A.expected_instalments(31, date(2026, 12, 1), date(2027, 3, 10))
    assert exp == [date(2026, 12, 31), date(2027, 1, 31), date(2027, 2, 28)]
    rec = [date(2027, 1, 2), date(2027, 2, 2)]                   # Dec paid on 2 Jan (holiday shift) -> fine
    al = A.sip_missing(exp, rec, date(2027, 3, 10))
    assert [a.key for a in al] == ["sip:2027-02-28"]
    assert A.sip_missing(exp, rec, date(2027, 3, 4)) == []       # still inside the 5-day grace


def test_fund_rules():
    old = {"ter": 0.20, "exit_load": "Nil"}
    assert A.fund_facts_changes(1, old, {"ter": 0.15, "exit_load": "Nil"}) == []
    k = [a.key for a in A.fund_facts_changes(1, old, {"ter": 0.25, "exit_load": "0.25% within 15 days", "as_of": "2027-01-31"})]
    assert k == ["fund:ter:1:0.25", "fund:exitload:1:0.25% within 15 days"]
    assert A.scheme_changes(1, "X Fund", [])[0].key == "fund:missing:1"
    assert A.scheme_changes(1, "X Fund", [{"name": "Y Fund"}])[0].kind == "fund"
    assert A.scheme_changes(1, "X Fund", [{"name": "x fund"}]) == []
    assert A.scheme_changes(1, "SBI Nifty 500 Index Fund- Direct Plan- Growth", [{"name": "SBI Nifty 500 Index Fund"}]) == []
    c, r = {"td": -0.004, "te": 0.002}, {"td": -0.0005, "te": 0.001}
    assert [a.key for a in A.tracking_vs_runner_up(c, r)] == ["fund:td"]
    assert A.tracking_vs_runner_up({"td": -0.001, "te": 0.009}, {"td": -0.001, "te": 0.004})[0].key == "fund:te"
    assert A.tracking_vs_runner_up(c, None) == []


def test_harvest_window_and_rebalance_rules():
    assert A.harvest_window(date(2027, 3, 1), True)[0].kind == "harvest"
    assert A.harvest_window(date(2027, 2, 28), True) == [] and A.harvest_window(date(2027, 3, 1), False) == []
    assert A.rebalance([("gold", 0.27, 0.2)])[0].text.startswith("REBALANCE: gold is 27%")


def test_guard_blocks_market_action_words():
    for bad in ("Markets fell 30%: consider reducing", "Pause the SIP", "Time to sell", "exit now", "move to cash"):
        with pytest.raises(ValueError):
            A.guard(bad, "summary")
    assert A.guard("FUND 1: exit-load terms changed", "fund")
    with pytest.raises(ValueError):
        A.guard("redeem 100 units", "harvest")                   # harvest text must be for approval
    assert A.guard("redeem 100 units and buy back - for your approval", "harvest")
    with pytest.raises(ValueError):
        A.guard("pause the SIP - for your approval", "harvest")


# ---------------------------------------------------------------- no market fall can produce an exit / sell message

def _con_with_crash(fall):
    con = store.connect(":memory:")
    days = pd.bdate_range("2025-01-01", "2026-11-27")
    path = np.linspace(0, 1, len(days))
    tri = 30000 * (1 + 0.3 * path) * np.where(path > 0.8, 1 + fall * (path - 0.8) / 0.2, 1)
    store.save_tri(con, [("NIFTY 500 TRI", d.date().isoformat(), float(v)) for d, v in zip(days, tri)])
    rows = []
    for code, k in ((147625, 1.0), (152731, 1.0005)):
        rows += [{"code": code, "name": f"F{code}", "isin": f"I{code}", "date": d.date().isoformat(), "nav": float(v / 1000 * k)}
                 for d, v in zip(days, tri)]
    store.save_nav(con, rows)
    store.add_txns(con, [{"date": "2025-02-05", "code": 147625, "isin": "I147625", "amount": 100000, "units": 3000, "nav": 33.33,
                          "kind": "purchase", "source": "csv"}])
    return con


CFG = {"fund": 147625, "runner_up": 152731, "watch": [], "index": "NIFTY 500", "targets": {}, "data_paths": [],
       "instalment": {"day": None, "amount": None, "start": None},
       "tax": {"ltcg": 0.125, "stcg": 0.20, "exempt": 125000, "lt_days": 365},
       "alerts": {"sip_grace_days": 5, "track_margin": 0.003, "disk_min_free": 0.10, "facts_max_age_days": 10 ** 6,
                  "stale_business_days": 2, "repeat_hours": 24, "disk_repeat_hours": 6}}


@pytest.mark.parametrize("fall", [0.0, -0.10, -0.25, -0.45, -0.64, -0.90])
def test_no_market_fall_produces_an_exit_or_sell_message(fall):
    con = _con_with_crash(fall)
    msgs = []
    sent = J.daily(CFG, con, now=datetime(2026, 11, 28, 7, 30), send=msgs.append, fetch=False)
    J.weekly(CFG, con, now=datetime(2026, 11, 28, 9), send=msgs.append)
    assert all(a.kind in {"data", "fund", "job"} for a in sent)          # nothing market-driven
    assert {a.key for a in sent} == set() or all(not a.key.startswith(("sip", "harvest")) for a in sent)
    for m in msgs:
        A.guard(m, "summary")                                              # raises on sell/exit/pause/reduce wording
    assert "the sip plan continues unchanged" in msgs[-1].lower()          # the weekly summary, whatever the fall
    dd = J.weekly_data(CFG, con, date(2026, 11, 28))["fund_dd"]
    assert dd <= 1e-9 and (fall == 0 or dd < fall / 2)                     # the crash really is in the data


# ---------------------------------------------------------------- weekly summary formatting

def test_weekly_summary_format():
    s = {"as_of": date(2026, 11, 28), "fund_name": "Motilal Oswal Nifty 500 Index Fund", "invested": 300000.0, "value": 330000.0,
         "xirr": 0.118, "td_ytd": -0.0012, "td_start": -0.0031, "fund_dd": -0.043, "index_falls": [1, 2, 3, 4, 5],
         "worst_fall": -0.64, "worst_fall_year": 2009, "lt_realised_fy": 25000.0, "exempt": 125000,
         "next_instalment": date(2026, 12, 5), "open_alerts": []}
    t = R.weekly_summary(s).splitlines()
    assert t[0] == "SIP weekly summary, 2026-11-28 - Motilal Oswal Nifty 500 Index Fund"
    assert t[1] == "Invested Rs 300,000 | value Rs 330,000 | gain Rs 30,000 (+10.0%) | XIRR +11.8%"
    assert t[2] == "Tracking difference vs Nifty 500 TRI: YTD -0.1%, since start -0.3%"
    assert "5 falls of 20%+ since 2006, the deepest -64% (2009); the SIP plan continues unchanged" in t[3]
    assert t[4] == "Long-term gains realised this FY: Rs 25,000; tax-free limit left Rs 100,000 of Rs 125,000."
    assert t[5] == "Next instalment: 2026-12-05." and t[-1] == "No action needed."
    t2 = R.weekly_summary({**s, "open_alerts": ["DATA: x"], "invested": None})
    assert "No SIP transactions recorded yet." in t2 and "No action needed" not in t2 and "Open alerts: DATA: x." in t2


def test_big_falls_counts_episodes():
    s = pd.Series([100, 70, 105, 104, 60, 110, 90], index=pd.date_range("2006-01-01", periods=7, freq="YE"))
    f = calc.big_falls(s, 0.20)
    assert [round(x[2], 2) for x in f] == [-0.30, -0.43]


# ---------------------------------------------------------------- alert de-duplication, disk parsing

def test_process_alerts_dedupes_repeats_and_resolves():
    con = store.connect(":memory:")
    a = A.Alert("stale:NAV", "data", "DATA: x")
    t0 = datetime(2026, 11, 30, 7)
    assert store.process_alerts(con, [a], ["stale:"], {"data": 24}, t0) == [a]
    assert store.process_alerts(con, [a], ["stale:"], {"data": 24}, t0 + timedelta(hours=2)) == []
    assert store.process_alerts(con, [a], ["stale:"], {"data": 24}, t0 + timedelta(hours=25)) == [a]
    store.process_alerts(con, [], ["disk:"], {"data": 24}, t0 + timedelta(hours=26))
    assert store.open_alerts(con) == ["DATA: x"]                  # other scope: still open
    store.process_alerts(con, [], ["stale:"], {"data": 24}, t0 + timedelta(hours=27))
    assert store.open_alerts(con) == []


def test_disk_remount():
    mounts = "/dev/sda2 / ext4 rw 0 0\n/dev/loop1 /mnt/sma ext4 rw,noatime 0 0\n"
    calls = []

    class R:
        returncode, stdout, stderr = 0, "", ""

    def run(cmd, **kw):
        calls.append(cmd)
        return R()
    items = [{"mount": "/mnt/sma", "image": "/img"}]
    assert D.remount(items, mounts, exists=lambda p: True, run=run) == [] and not calls        # already mounted
    assert D.remount(items, "/dev/sda2 / ext4 rw 0 0\n", exists=lambda p: False, run=run) == []  # disk still away
    assert D.remount(items, "/dev/sda2 / ext4 rw 0 0\n", exists=lambda p: True, run=run) == [("/mnt/sma", True, "")]
    assert calls == [["sudo", "-n", "/usr/bin/mount", "/mnt/sma"]]
    R.returncode, R.stderr = 1, "sudo: a password is required"
    assert D.remount(items, "", exists=lambda p: True, run=run)[0][1] is False


def test_disk_parsing():
    mounts = "/dev/sdb2 / ext4 rw,noatime 0 0\n/dev/loop1 /mnt/sma ext4 rw,noatime,emergency_ro 0 0\n" \
             "/dev/sda1 /mnt/ehd exfat ro,relatime 0 0\n"
    assert D.is_read_only(D.mount_options("/mnt/sma/sma-data", mounts))        # emergency_ro counts (28 Nov)
    assert D.is_read_only(D.mount_options("/mnt/ehd/x", mounts)) and not D.is_read_only(D.mount_options("/home/x", mounts))
    dm = "[100.0] usb 1-1: new device\n[86000.5] I/O error, dev sda, sector 1\n[90000.0] EXT4-fs error (device loop1)\n"
    assert len(D.io_errors(dm, 90100.0)) == 2 and len(D.io_errors(dm, 200000.0)) == 0
    assert len(D.io_errors("[500.0] nfs: server 192.168.29.129 not responding, still trying\n", 600.0)) == 1


def test_amfi_ter_picks_latest_direct_ter(monkeypatch):
    pages = {"50": [{"data": [{"Scheme_Name": "Other Fund", "TER_Date": "2026-11-27T00", "D_TER": "0.9"}], "meta": {"pageCount": 1}}],
             "52": [{"data": [{"Scheme_Name": "SBI Nifty 500 Index Fund", "TER_Date": "2026-11-01T00", "D_TER": "0.3400"},
                              {"Scheme_Name": "SBI Nifty 500 Index Fund", "TER_Date": "2026-11-26T00", "D_TER": "0.3600"}],
                     "meta": {"pageCount": 1}}]}

    class Resp:
        def __init__(self, d):
            self.d = d

        def json(self):
            return self.d
    monkeypatch.setattr(S, "get", lambda url, **kw: Resp(pages[url.split("strCat=")[1].split("&")[0]][0]))
    t = S.amfi_ter(22, "11-2026", "SBI Nifty 500 Index Fund- Direct Plan- Growth", cats=("50", "52"), pause=0)
    assert t["ter"] == 0.36 and t["date"] == "2026-11-26"
    assert S.amfi_ter(22, "11-2026", "Missing Fund", cats=("50",), pause=0) is None


# ---------------------------------------------------------------- two funds (owner's 50/50, 2026-12-01)

CFG2 = {**CFG, "fund": 147625, "runner_up": 152731,
        "funds": [{"code": 147625, "name": "MO Nifty 500", "index": "NIFTY 500", "runner_up": 152731, "weight": 0.5},
                  {"code": 152881, "name": "Nippon Mom 50", "index": "NIFTY500 MOMENTUM 50", "runner_up": 153244, "weight": 0.5}],
        "instalment": {"day": 5, "amount": 100000, "start": "2026-10-05"}}


def _con_two_funds(mom_nav=10.0):
    con = store.connect(":memory:")
    days = pd.bdate_range("2026-09-01", "2026-11-27")
    store.save_tri(con, [("NIFTY 500 TRI", d.date().isoformat(), 1000.0) for d in days] +
                   [("NIFTY500 MOMENTUM 50 TRI", d.date().isoformat(), 1000.0) for d in days])
    rows = []
    for code, v in ((147625, 10.0), (152731, 10.0), (152881, mom_nav), (153244, 10.0)):
        rows += [{"code": code, "name": f"F{code}", "isin": f"I{code}", "date": d.date().isoformat(), "nav": v} for d in days]
    store.save_nav(con, rows)
    for d in ("2026-10-05", "2026-11-05"):
        store.add_txns(con, [{"date": d, "code": c, "isin": f"I{c}", "amount": 50000, "units": 5000, "nav": 10.0,
                              "kind": "purchase", "source": "csv"} for c in (147625, 152881)])
    return con


def test_two_funds_config_helpers():
    assert [f["code"] for f in J.funds(CFG2)] == [147625, 152881]
    assert J.indices(CFG2) == ["NIFTY 500", "NIFTY500 MOMENTUM 50"]
    assert J.targets(CFG2) == {147625: 0.5, 152881: 0.5} and J.targets(CFG) == {}
    assert set(J.all_codes(CFG2)) >= {147625, 152731, 152881, 153244}
    assert [f["code"] for f in J.funds(CFG)] == [147625]                   # single-fund config unchanged


def test_two_funds_weekly_and_heartbeat():
    con = _con_two_funds()
    s = J.weekly_data(CFG2, con, date(2026, 11, 28))
    assert s["invested"] == 200000 and abs(s["value"] - 200000) < 1e-6 and len(s["per_fund"]) == 2
    msg = R.weekly_summary(s)
    assert "MO Nifty 500" in msg and "NIFTY500 MOMENTUM 50 TRI" in msg and "50% of total" in msg
    hb = J.heartbeat(CFG2, con, date(2026, 11, 28))
    assert "147625 NAV" in hb and "152881 NAV" in hb and "NIFTY500 MOMENTUM 50" in hb


def test_two_funds_rebalance_redirects_new_money_only():
    con = _con_two_funds(mom_nav=14.0)                                     # momentum fund now 58% of the total
    msgs = []
    sent = J.daily(CFG2, con, now=datetime(2026, 12, 1, 7, 30), send=msgs.append, fetch=False)
    rb = [a for a in sent if a.kind == "rebalance"]
    assert rb and any("Nippon Mom 50" in a.text for a in rb)
    for m in msgs:
        A.guard(m, "summary")                                              # never a sell/reduce wording
    assert all("direct the next SIP" in a.text for a in rb)


def test_two_funds_missing_instalment_is_per_fund():
    con = _con_two_funds()
    con.execute("DELETE FROM txn WHERE code=152881 AND date='2026-11-05'")
    con.commit()
    sent = J.daily(CFG2, con, now=datetime(2026, 11, 20, 7, 30), send=lambda m: None, fetch=False)
    keys = {a.key for a in sent if a.kind == "sip"}
    assert keys == {"sip:152881:2026-11-05"}


def test_txn_key_includes_fund_and_old_db_migrates(tmp_path):
    import sqlite3
    p = str(tmp_path / "old.db")
    old = sqlite3.connect(p)
    old.execute("CREATE TABLE txn (date TEXT, code INTEGER, isin TEXT, amount REAL, units REAL, nav REAL, kind TEXT, "
                "source TEXT, PRIMARY KEY (date, units, nav))")
    old.execute("INSERT INTO txn VALUES ('2026-10-05', 147625, 'I1', 50000, 5000, 10.0, 'purchase', 'csv')")
    old.commit(); old.close()
    con = store.connect(p)
    assert len(store.txns(con)) == 1                                       # existing row kept
    n = store.add_txns(con, [{"date": "2026-10-05", "code": 152881, "isin": "I2", "amount": 50000, "units": 5000,
                              "nav": 10.0, "kind": "purchase", "source": "csv"}])
    assert n == 1 and len(store.txns(con)) == 2                            # same day/units/NAV, other fund: kept
    assert store.add_txns(con, [{"date": "2026-10-05", "code": 152881, "isin": "I2", "amount": 50000, "units": 5000,
                                 "nav": 10.0, "kind": "purchase", "source": "csv"}]) == 0   # true duplicate: ignored
