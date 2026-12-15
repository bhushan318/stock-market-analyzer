"""Trials 58-63 (DECISIONS 0h): selection rules use only information available at 12:15."""

import datetime as dt

import pandas as pd

from auditor.select10 import pick_rising_trend, pick_strong_sector, pick_strong_today, simulate_y, trend_tables


def test_strong_today_and_sector():
    m = pd.Series({"A": 0.02, "B": -0.01, "C": 0.01, "D": 0.03})
    assert pick_strong_today(m, 2) == ["D", "A"]
    sec = pd.Series({"A": "bank", "B": "bank", "C": "it", "D": "it"})
    assert pick_strong_sector(m, sec, 3) == ["D", "C", "A"]          # it avg 2% > bank avg 0.5%


def test_rising_trend_needs_above_average():
    r = pd.Series({"A": 0.10, "B": 0.20, "C": 0.05})
    ab = pd.Series({"A": True, "B": False, "C": True})
    assert pick_rising_trend(r, ab, 10) == ["A", "C"]


def test_trend_uses_only_previous_closes():
    days = [dt.date(2026, 1, 1) + dt.timedelta(days=k) for k in range(23)]
    d = pd.DataFrame({"symbol": "A", "day": days, "close": [100.0] * 22 + [1000.0]})
    r, above = trend_tables(d)[("A", days[22])]
    assert r == 0.0 and not above                                     # today's jump to 1000 is not used


def test_portfolio_same_day_win():
    day = dt.date(2026, 1, 1)
    info = {("A", day): {"entry_open": 100.0, "high_after": 100.3, "day_high": 100.3, "close": 100.0}}
    r = simulate_y([day, dt.date(2026, 1, 2)], {day: ["A"]}, info, 0, capital=1e5, slots=1, slip=0)
    assert [t["kind"] for t in r["trades"]] == ["same_day"] and r["final"] > 1e5
