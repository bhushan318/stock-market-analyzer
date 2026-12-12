import numpy as np
import pandas as pd

from auditor import lumpsum as L


def _days(n):
    return pd.bdate_range("2020-01-01", periods=n)


def test_plan_invest_now_and_stagger():
    D = _days(120)
    fall = np.zeros(len(D))
    assert L.plan("A", D, 0, fall) == [(0, 1.0)]
    b = L.plan("B", D, 0, fall)
    assert [D[i].month for i, _ in b] == [1, 2, 3] and all(D[i].day <= 3 for i, _ in b)
    assert abs(sum(s for _, s in b) - 1) < 1e-12


def test_plan_wait_buys_day_after_fall_or_at_deadline():
    D = _days(400)
    fall = np.zeros(len(D))
    fall[30] = -0.10
    assert L.plan("C", D, 0, fall) == [(31, 1.0)]
    fall[30] = -0.099
    i, share = L.plan("C", D, 0, fall)[0]
    assert share == 1.0 and D[i] >= D[0] + pd.DateOffset(months=12) and D[i - 1] < D[0] + pd.DateOffset(months=12)


def test_cash_waiting_earns_interest():
    D = _days(300)
    nav = np.ones((len(D), 2))
    now = L.value_after_tax([(0, 1.0)], D, nav, 0, 299)
    later = L.value_after_tax([(250, 1.0)], D, nav, 0, 299)
    assert abs(now - L.AMOUNT) < 1e-6 and later > now
