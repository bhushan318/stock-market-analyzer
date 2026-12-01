"""Trials 64-68 (DECISIONS 0i): ORB entries/stops and RSI(2) signals without look-ahead."""

import numpy as np
import pandas as pd

from auditor.orb import rel_volume, trade_a, trade_b
from auditor.rsi2 import signals, simulate, wilder_rsi


def day(rows):
    return pd.DataFrame(rows, columns=["hm", "open", "high", "low", "close"])


def test_orb_a_green_first_bar_buys_next_open_and_stops_at_first_low():
    b = day([["09:15", 100, 101, 99.5, 100.8], ["09:20", 100.9, 101, 99.4, 99.6], ["09:25", 99.6, 100, 99, 99.5]])
    e, x, why = trade_a(b, slip=0, stop_slip=0)
    assert e == 100.9 and why == "stop" and x == 99.5
    red = day([["09:15", 100, 101, 99.5, 99.8], ["09:20", 99.8, 100, 99, 99.5], ["09:25", 99.5, 100, 99, 99.6]])
    assert trade_a(red) is None


def test_orb_b_breakout_and_close_exit():
    b = day([["09:15", 100, 100.5, 99.5, 100], ["09:20", 100, 100.4, 99.6, 100], ["09:25", 100, 100.3, 99.7, 100.1],
             ["09:30", 100.2, 100.8, 100.1, 100.7], ["15:25", 100.7, 101.5, 100.6, 101.2]])
    e, x, why = trade_b(b, slip=0, stop_slip=0)
    assert e == 100.5 and why == "close" and x == 101.2
    same_bar = b.copy(); same_bar.loc[3, "low"] = 99.4
    assert trade_b(same_bar, slip=0, stop_slip=0)[2] == "stop"


def test_rel_volume_uses_previous_days_only():
    v = pd.DataFrame({"A": [10.0] * 10 + [30.0]})
    assert np.isclose(rel_volume(v, 10)["A"].iloc[-1], 3.0)


def test_rsi_and_signals_no_lookahead():
    c = np.r_[np.linspace(100, 200, 250), [190, 185]]
    r = wilder_rsi(c)
    assert r[-1] < 10 and r[100] > 90
    en, ex = signals(c)
    assert en[-1] and not en[-3]
    c2 = c.copy(); c2[-1] = 500.0
    en2, _ = signals(c2)
    assert en2[-2] == en[-2]                                  # the future close does not change yesterday's signal


def test_rsi_simulate_trades_next_close():
    dates = pd.date_range("2020-01-01", periods=6, freq="D")
    close = np.array([100.0, 100, 101, 102, 103, 104])
    enter = np.array([True, False, False, False, False, False])
    exit_ = np.array([False, False, True, False, False, False])
    r = simulate(dates, close, enter, exit_, 0, 6)
    assert len(r["trades"]) == 1 and r["trades"][0] > 0     # bought at day-1 close 100, sold at day-3 close 102
