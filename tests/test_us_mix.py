"""US slice SIP test helpers (auditor/us_mix.py)."""

import pandas as pd
import pytest

from auditor import us_mix as M
from auditor.us_data import clean_fx


def test_us_tax_24_months_no_exemption_and_spread():
    end = pd.Timestamp("2026-06-01")
    groups = ["in", "us"]
    gross = 1000 * 200 * 0.995                       # spread lost on the sale
    # US lot held 20 months: short-term at 30% slab
    lots = [(pd.Timestamp("2024-10-01"), 1, 1000.0, 100.0)]
    assert M.after_tax(lots, [0.0, 200.0], end, groups) == pytest.approx(gross - 0.30 * (gross - 100000))
    # held 30 months: 12.5%, no ₹1.25 lakh exemption
    lots = [(pd.Timestamp("2023-12-01"), 1, 1000.0, 100.0)]
    assert M.after_tax(lots, [0.0, 200.0], end, groups) == pytest.approx(gross - 0.125 * (gross - 100000))
    # same gain on an Indian lot: 12.5% only above ₹1.25 lakh
    lots = [(pd.Timestamp("2023-12-01"), 0, 1000.0, 100.0)]
    assert M.after_tax(lots, [300.0, 0.0], end, groups) == pytest.approx(300000 - 0.125 * (200000 - 125000))


def test_flat_market_us_loses_only_spread():
    idx = pd.bdate_range("2020-01-01", "2020-12-31")
    N = pd.DataFrame({"N500": 10.0, "SP500": 10.0}, index=idx)
    invested = 12 * 100000
    r = M.simulate(N, {"SP500": 1.0}, "2020-01-01", "2020-12-31")
    assert r["final"] == pytest.approx(invested * 0.995 * 0.995)     # spread in and out; the loss carries no tax
    r = M.simulate(N, {"N500": 1.0}, "2020-01-01", "2020-12-31")
    assert r["final"] == pytest.approx(invested)


def test_clean_fx_drops_isolated_spike():
    s = pd.Series([50.0, 50.1, 55.0, 50.2, 50.3], index=pd.bdate_range("2012-01-02", periods=5))
    good, bad = clean_fx(s)
    assert list(bad.index) == [s.index[2]] and len(good) == 4
