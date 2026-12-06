"""Trials 43-54 (DECISIONS 0f): intraday charges, bar-by-bar exits, bootstrap."""

import numpy as np
import pandas as pd

from auditor.midday import clean_day, day_bootstrap, intraday_charges, net_pnl, trade


def bars(rows):
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"])


def test_charges_match_published_rates():
    c1 = intraday_charges(1e5, 1e5)            # brokerage 20+20, STT 25, txn 5.94, GST, stamp 3
    assert 80 < c1 < 85
    c10 = intraday_charges(1e6, 1e6)
    assert 395 < c10 < 405 and c10 / 1e6 < c1 / 1e5       # 40 + 250 + 59.4 + 2 + 18.3 + 30


def test_target_stop_time_and_same_bar_rule():
    b = bars([[100, 100.05, 99.9, 100], [100, 100.3, 99.95, 100.2]])
    e, x, why = trade(b, 0.002, None, slip=0)
    assert why == "target" and np.isclose(x, 100.2)
    b2 = bars([[100, 100.5, 99.6, 100]])                     # target and stop inside one bar -> stop
    assert trade(b2, 0.002, 0.003, slip=0)[2] == "stop"
    b3 = bars([[100, 100.1, 99.9, 100], [100, 100.1, 99.9, 99.95]])
    e, x, why = trade(b3, 0.002, 0.003, slip=0)
    assert why == "time" and np.isclose(x, 99.95)


def test_net_pnl_small_target_barely_covers_charges():
    assert net_pnl(100.0, 100.1, 1e5) < 25 and net_pnl(100.0, 100.0, 1e5) < -80


def test_clean_day_and_bootstrap():
    assert clean_day(bars([[100, 101, 99, 100], [100, 101, 99, 100.5]]))
    assert not clean_day(bars([[100, 101, 99, 100], [100, 130, 99, 125]]))
    d = pd.DataFrame({"day": [1, 1, 2, 2, 3], "pnl": [10.0, 5.0, 8.0, 2.0, 6.0]})
    assert day_bootstrap(d, n=200) == 1.0
    d2 = pd.DataFrame({"day": [1, 2, 3, 4], "pnl": [10.0, -10.0, 10.0, -10.0]})
    assert 0.2 < day_bootstrap(d2, n=2000) < 0.8
