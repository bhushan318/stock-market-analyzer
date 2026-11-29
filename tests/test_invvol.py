"""Inverse-volatility sizing (DECISIONS.md 0c)."""

import numpy as np
import pytest

from auditor.engine import invvol_mult
from auditor.invvol import verdict


def test_invvol_mult_normalised_and_capped():
    vol = np.array([0.2, 0.4, 0.8, np.nan])
    m = [invvol_mult(vol, [0], [1, 2], j) for j in (0, 1, 2)]
    assert np.mean(m) == pytest.approx(1.0)                       # average slot unchanged
    assert m[0] > m[1] > m[2] and m[0] / m[2] == pytest.approx(4)  # 4x volatility -> 1/4 the money
    assert invvol_mult(vol, [0], [3], 3) == 1.0                    # missing sigma -> equal slot
    assert invvol_mult(np.array([0.05, 1.0, 1.0]), [], [0, 1, 2], 0) == 2.0   # capped at 20%


def test_verdict_rules():
    base = {"P1": (0.16, -0.42), "P2": (0.21, -0.35), "P3": (0.23, -0.35)}
    better = {p: (c + 0.02, d) for p, (c, d) in base.items()}
    safer = {p: (c - 0.004, d + 0.05) for p, (c, d) in base.items()}
    worse = {**base, "P2": (0.19, -0.20)}
    assert verdict(base, better) == (True, False)
    assert verdict(base, safer) == (False, True)
    assert verdict(base, worse) == (False, False)
