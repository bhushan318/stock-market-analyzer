"""SIP mix test helpers (auditor/sip_mix.py)."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from auditor import sip_mix as M


def test_allocate_redirects_without_selling():
    a = M.allocate([80000, 20000], [0.7, 0.3], 100000)
    assert a.sum() == pytest.approx(100000) and (a >= 0).all()
    after = np.array([80000, 20000]) + a
    assert (after / after.sum()).tolist() == pytest.approx([0.7, 0.3])   # back on target, nothing sold
    assert M.allocate([0, 0], [0.7, 0.3], 1000).tolist() == pytest.approx([700, 300])
    assert M.allocate([900000, 0], [0.7, 0.3], 1000).tolist() == pytest.approx([0, 1000])


def test_after_tax_fifo_terms_and_exemption():
    end = pd.Timestamp("2026-06-01")
    lots = [(pd.Timestamp("2024-01-01"), 0, 1000.0, 100.0), (pd.Timestamp("2026-01-01"), 0, 100.0, 450.0)]
    v = M.after_tax_value(lots, [400.0, 0.0], end)
    # LT gain 300,000 -> 12.5% of 175,000 = 21,875; ST loss -5,000 nets against LT: 12.5% of 170,000 = 21,250
    assert v == pytest.approx(440000 - 21250)


def test_simulate_flat_market_and_split():
    idx = pd.bdate_range("2020-01-01", "2021-12-31")
    N = pd.DataFrame({M.N500: 10.0, M.MOM: 10.0}, index=idx)
    r = M.simulate(N, (0.7, 0.3), "2020-01-01", "2021-12-31")
    assert r["xirr"] == pytest.approx(0.0, abs=1e-6) and r["invested"][-1] == 24 * 100000
    st = M.window_stats(r, M.simulate(N, (1.0, 0.0), "2020-01-01", "2021-12-31"))
    assert st["share_days_behind_n500"] == 0 and st["worst_fall"] == pytest.approx(0)
