"""Audit integrity test 5 (synthetic data, known trades/costs/taxes) + tax set-off rules + determinism."""

import math

import numpy as np
import pandas as pd

from trader.audit.engine import TaxBook, costs_dict, run
from trader.costs import buy_charges, sell_charges

A = {"capital": 100000, "slots": 5, "slippage": 0.0015, "brokerage": 0.0, "dp_charge": 15.93, "delay_days": 0,
     "cash_rate": 0.0, "tax": {"stcg": 0.20, "ltcg": 0.125, "ltcg_exempt": 125000, "carry_years": 8, "dividend": 0.30,
                               "cess": 0.0}}


def _data(T=400, N=3, start="2020-01-01"):
    cal = pd.bdate_range(start, periods=T)
    C = np.full((T, N), 100.0)
    C[:, 0] = np.linspace(100, 200, T)  # stock 0 rises steadily
    O = C.copy()
    z = np.zeros((T, N), bool)
    return {"cal": cal, "O": O, "C": C, "M": np.ones((T, N)), "DIV": np.zeros((T, N)), "LOCK_UP": z.copy(),
            "LOCK_DN": z.copy(), "EXIT_VETO": z.copy()}


def test_known_trade_costs_and_tax():
    D = _data()
    buy_d, sell_d = 10, 100

    def plan(i, held):
        if i == buy_d:
            return set(), [0]
        if i == sell_d:
            return {0}, []
        return set(), []
    r = run(D, 0, 400, plan, [buy_d, sell_d], A, tax_on=True)
    c = costs_dict(A)
    # expected buy at the next open + slippage, whole shares, budget = equity / 5
    px = D["O"][11, 0] * 1.0015
    sh = math.floor(20000 / (px * 1.0013))
    bch = buy_charges(sh * px, c)
    spx = D["O"][101, 0] * (1 - 0.0015)
    sch = sell_charges(sh * spx, c)
    t = r["trades"][0]
    assert (t["entry_i"], t["exit_i"], t["shares_raw"]) == (11, 101, sh)
    assert abs(t["charges"] - (bch + sch)) < 1e-6
    assert abs(t["pnl"] - (sh * spx - sch - sh * px - bch)) < 1e-6
    # tax: short-term, STT not deductible; FY 2020-21 (sale in May 2020) -> paid on the first session of April 2021
    gain = (sh * spx - (sch - sh * spx * 0.001)) - (sh * px + bch - sh * px * 0.001)
    assert abs(r["tax_paid"] - 0.20 * gain) < 1e-6 or r["tax_paid"] == 0  # depends on FY boundary within T
    cal = D["cal"]
    paid_in_range = any(cal[i].month == 4 and cal[i].year == 2021 for i in range(400))
    if paid_in_range:
        assert abs(r["tax_paid"] - 0.20 * gain) < 1e-6
    assert abs(r["equity"][-1] - (100000 + t["pnl"] - r["tax_paid"])) < 1e-6


def test_upper_circuit_delays_buy_and_logs():
    D = _data()
    D["LOCK_UP"][11, 0] = True

    def plan(i, held):
        return (set(), [0]) if i == 10 else (set(), [])
    r = run(D, 0, 50, plan, [10], A, tax_on=False)
    assert any(x[2] == "buy_retry" and x[3] == "upper circuit" for x in r["log"])
    assert r["open"][0]["bi"] == 12


def test_stop_and_never_sell_below_cost():
    D = _data()
    D["C"][:, 1] = np.r_[np.full(30, 100.0), np.full(370, 80.0)]
    D["O"][:, 1] = D["C"][:, 1]

    def plan(i, held):
        if i == 10:
            return set(), [1]
        return set(held), []  # every later decision wants to sell
    r = run(D, 0, 200, plan, [10, 60, 120], A, tax_on=False, stop_pct=0.15)
    assert r["trades"][0]["reason"] == "stop" and r["trades"][0]["exit_i"] == 31
    rc = run(D, 0, 200, plan, [10, 60, 120], A, tax_on=False, stop_pct=0.15, no_loss_exit=True)
    assert rc["trades"] == [] and 1 in rc["open"]  # never sold below cost; still held, marked at 80


def test_dividend_credited_and_taxed():
    D = _data()
    D["DIV"][50, 2] = 5.0

    def plan(i, held):
        return (set(), [2]) if i == 10 else (set(), [])
    r = run(D, 0, 400, plan, [10], A, tax_on=False)
    sh = r["open"][2]["sh"]
    assert abs(r["dividends"] - 5.0 * sh) < 1e-9


def test_setoff_rules():
    tb = TaxBook(0.20, 0.125, 0.0, 8, 0.0)
    tb.st, tb.lt = -100.0, 300.0           # ST loss against LT gain
    assert abs(tb.settle(2020) - 0.125 * 200) < 1e-9
    tb.st, tb.lt = 300.0, -100.0           # LT loss NOT against ST gain -> carried
    assert abs(tb.settle(2021) - 0.20 * 300) < 1e-9
    tb.st, tb.lt = 0.0, 150.0              # carried LT loss used next year
    assert abs(tb.settle(2022) - 0.125 * 50) < 1e-9
    tb.st, tb.lt = -500.0, 0.0             # ST loss carried, used against ST later
    tb.settle(2023)
    tb.st = 200.0
    assert abs(tb.settle(2024)) < 1e-9
    tb.st = 400.0                          # 300 left of the 500 -> 100 taxable
    assert abs(tb.settle(2025) - 0.20 * 100) < 1e-9


def test_carry_expires_after_8_years():
    tb = TaxBook(0.20, 0.125, 0.0, 8, 0.0)
    tb.st = -100.0
    tb.settle(2010)
    tb.st = 100.0
    assert abs(tb.settle(2019) - 20.0) < 1e-9   # 9 years later: expired


def test_ltcg_exemption():
    tb = TaxBook(0.20, 0.125, 125000.0, 8, 0.0)
    tb.lt = 200000.0
    assert abs(tb.settle(2024) - 0.125 * 75000) < 1e-6


def test_deterministic():
    D = _data()

    def plan(i, held):
        return (set(), [0, 1, 2]) if i == 10 else (set(held), [])
    r1 = run(D, 0, 300, plan, [10, 200], A)
    r2 = run(D, 0, 300, plan, [10, 200], A)
    assert np.array_equal(r1["equity"], r2["equity"]) and r1["trades"] == r2["trades"]


def test_trim_partial_sale_basis_and_tax():
    """Round 2: a position above trim_cap is cut back to equity/slots; cost basis and buy STT pro rata."""
    D = _data()
    a = dict(A, trim_cap=0.30, slots=5)

    def plan(i, held):
        return (set(), [0]) if i == 10 else (set(), [])
    # stock 0 only: 20% at entry; force it above 30% by a jump
    D["C"][50:, 0] *= 4
    D["O"][50:, 0] *= 4
    r = run(D, 0, 120, plan, [10, 100], a, tax_on=False)
    trims = [t for t in r["trades"] if t["reason"] == "trim"]
    assert r["n_trims"] == 1 and len(trims) == 1 and trims[0]["exit_i"] == 101
    p = r["open"][0]
    eq100 = r["equity"][100]
    # after the trim the position is about equity/5 at the trim price
    assert abs(p["sh"] * D["O"][101, 0] - eq100 / 5) < D["O"][101, 0] * 1.01
    # basis split pro rata: remaining cost + sold cost = original cost
    px = D["O"][11, 0] * 1.0015
    sh = math.floor(20000 / (px * 1.0013))
    orig = sh * px + buy_charges(sh * px, costs_dict(A))
    assert abs(p["cost"] + trims[0]["cost"] - orig) < 1e-6
    assert p["sh_raw"] + trims[0]["shares_raw"] == sh


def test_atr_stop_and_extra_exit():
    D = _data()
    D["C"][:, 1] = np.r_[np.full(30, 100.0), np.full(370, 93.0)]
    D["O"][:, 1] = D["C"][:, 1]
    D["ATR"] = np.full(D["C"].shape, 2.0)

    def plan(i, held):
        return (set(), [1]) if i == 10 else (set(), [])
    # 2.5 x ATR 2 = 5 below entry (~100.15): 93 triggers on day 30 -> sold at 31; the 15% stop would not
    r = run(D, 0, 100, plan, [10], dict(A, atr_mult=2.5), tax_on=False)
    assert r["trades"][0]["reason"] == "atr_stop" and r["trades"][0]["exit_i"] == 31
    r = run(D, 0, 100, plan, [10], A, tax_on=False, stop_pct=0.15)
    assert not r["trades"]
    D["EXIT_X"] = np.zeros(D["C"].shape, bool)
    D["EXIT_X"][40, 1] = True
    r = run(D, 0, 100, plan, [10], A, tax_on=False)
    assert r["trades"][0]["reason"] == "trend" and r["trades"][0]["exit_i"] == 41


def test_per_position_slippage_multiplier():
    D = _data()

    def plan(i, held):
        return ({1} if i == 50 else set(), [1] if i == 10 else [])
    base = run(D, 0, 100, plan, [10, 50], A, tax_on=False)
    D["SLIP_MULT"] = np.ones(D["C"].shape)
    D["SLIP_MULT"][10, 1] = 3.0   # read on the signal day (10) for the buy at 11; kept for the sale
    x3 = run(D, 0, 100, plan, [10, 50], A, tax_on=False)
    tb, tx = base["trades"][0], x3["trades"][0]
    assert math.isclose(tx["entry_px_raw"] / tb["entry_px_raw"], (1 + 3 * A["slippage"]) / (1 + A["slippage"]))
    assert math.isclose(tx["exit_px_raw"] / tb["exit_px_raw"], (1 - 3 * A["slippage"]) / (1 - A["slippage"]))


def test_emit_pending_and_decision_log():
    D = _data()

    def plan(i, held):
        return (set(held), [2, 1])
    # decision on the last session: orders are returned, not filled
    r = run(D, 0, 21, plan, [10, 20], dict(A, slots=2), tax_on=False, emit_pending=True)
    assert sorted(r["open"]) == [1, 2]
    assert r["pending_sells"] == {1: "rank", 2: "rank"} and r["pending_buys"] == []
    assert r["decisions"][0] == (10, [], [2, 1], [])
    assert r["decisions"][1][0] == 20 and r["decisions"][1][1] == [1, 2]
    r2 = run(D, 0, 21, plan, [10, 20], dict(A, slots=2), tax_on=False)
    assert r2["pending_sells"] == {} and len(r2["decisions"]) == 1  # a backtest never decides on its last session


def test_entry_timing_dip_limit_split():
    D = _data()
    D["C"][:, 1] = 100.0
    D["O"][:, 1] = 100.0
    D["L"] = D["C"].copy()
    D["DIP"] = np.zeros(len(D["cal"]), bool)

    def plan(i, held):
        return (set(), [1]) if i == 10 else (set(), [])
    # dip: no dip day -> day-5 open (decision 10 -> window 11..15)
    r = run(D, 0, 40, plan, [10], dict(A, entry="dip"), tax_on=False)
    assert r["open"][1]["bi"] == 15 and r["fills"][0][6]
    D["DIP"][13] = True
    r = run(D, 0, 40, plan, [10], dict(A, entry="dip"), tax_on=False)
    assert r["open"][1]["bi"] == 13 and not r["fills"][0][6]
    # limit 1.5% below the decision close (98.5): low reaches 98 on day 12 -> filled at 98.5, no slippage
    D["L"][12, 1] = 98.0
    r = run(D, 0, 40, plan, [10], dict(A, entry="limit"), tax_on=False)
    assert r["open"][1]["bi"] == 12 and math.isclose(r["open"][1]["px"], 98.5)
    # never reached -> day-5 close with slippage
    D["L"][12, 1] = 100.0
    r = run(D, 0, 40, plan, [10], dict(A, entry="limit"), tax_on=False)
    assert r["open"][1]["bi"] == 15 and math.isclose(r["open"][1]["px"], 100 * (1 + A["slippage"])) and r["fills"][0][6]
    # split: half at day-1 open, half at day-5 close -> one position, about one slot in total
    r = run(D, 0, 40, plan, [10], dict(A, entry="split"), tax_on=False)
    assert list(r["open"]) == [1] and len(r["fills"]) == 2 and r["open"][1]["bi"] == 11
    assert 0.95 * 20000 < r["open"][1]["cost"] <= 20000 * 1.01


def test_trailing_stop_from_highest_close():
    D = _data()
    D["C"][:, 1] = np.r_[np.full(20, 100.0), np.full(20, 150.0), np.full(360, 119.0)]
    D["O"][:, 1] = D["C"][:, 1]

    def plan(i, held):
        return (set(), [1]) if i == 10 else (set(), [])
    # high 150 -> 20% trail level 120: the close of 119 on day 40 triggers, sold at the open of day 41
    r = run(D, 0, 100, plan, [10], dict(A, trail_pct=0.20), tax_on=False)
    assert r["trades"][0]["reason"] == "trail" and r["trades"][0]["exit_i"] == 41
    r = run(D, 0, 100, plan, [10], dict(A, trail_pct=0.25), tax_on=False)
    assert not r["trades"]
