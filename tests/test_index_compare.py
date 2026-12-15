"""Index comparison metrics (auditor/index_compare.py)."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from auditor import index_compare as I


def test_cagr_dd_worst_year_and_rolling():
    idx = pd.date_range("2010-01-01", "2012-01-01", freq="D")
    s = pd.Series(100 * 1.1 ** ((idx - idx[0]).days / 365.25), index=idx)
    assert I.cagr(s) == pytest.approx(0.10, abs=1e-6)
    t = pd.Series([100, 120, 60, 90, 130], index=pd.date_range("2010-12-31", periods=5, freq="YE"))
    assert I.max_dd(t) == pytest.approx(-0.5)
    assert I.worst_year(t) == (pytest.approx(-0.5), 2012)
    m = pd.Series(100 * 1.01 ** np.arange(130), index=pd.date_range("2010-01-31", periods=130, freq="ME"))
    assert I.rolling_cagr(m, 5).dropna().iloc[0] == pytest.approx(1.01 ** 12 - 1)


def test_xirr_and_sip_xirr():
    assert I.xirr([(date(2021, 1, 1), -100.0), (date(2022, 1, 1), 110.0)]) == pytest.approx(0.10, abs=1e-6)
    idx = pd.bdate_range("2020-01-01", "2022-12-30")
    flat = pd.Series(100.0, index=idx)
    assert I.sip_xirr(flat) == pytest.approx(0.0, abs=1e-6)
