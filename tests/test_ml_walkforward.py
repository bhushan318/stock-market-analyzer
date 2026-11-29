"""Q10 walk-forward (trader/audit/ml.py): purge and past-only model choice."""

import numpy as np
import pandas as pd

from trader.audit import ml


def _panel(years=(2010, 2011, 2012, 2013), per_date=25, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    i = 0
    for y in years:
        for m in range(1, 13):
            i += 21
            d = pd.Timestamp(year=y, month=m, day=28)
            x = rng.random(per_date)
            rows.append(pd.DataFrame({"k": i // 21, "i": i, "j": np.arange(per_date), "date": d, "year": y,
                                      "fwd3": x + rng.normal(0, 1, per_date)}))
    P = pd.concat(rows, ignore_index=True)
    P["target"] = P.groupby("date").fwd3.rank(pct=True)
    for f in ml.FEATURES:
        P["X_" + f] = rng.random(len(P))
    return P


def test_purge_no_training_label_overlaps_test_year(monkeypatch):
    P = _panel()
    seen = {}

    class Spy:
        def __init__(self):
            self.coef_ = np.ones(len(ml.FEATURES))

        def fit(self, X, y):
            seen.setdefault("n", []).append(len(X))
            return self

        def predict(self, X):
            return np.zeros(len(X))
    monkeypatch.setattr(ml, "make_model", lambda m, seed=0: Spy())
    monkeypatch.setattr(ml, "importances", lambda m, model: np.ones(len(ml.FEATURES)) / len(ml.FEATURES))
    pred, _ = ml.walk_forward(P, ml.FEATURES)
    # first test year 2012: training rows need i + 64 <= first 2012 decision index
    first = P[P.year == 2012].i.min()
    expect = len(P[(P.year < 2012) & (P.i + 64 <= first)])
    assert seen["n"][0] == expect and expect < len(P[P.year < 2012])
    assert pred[P.year < 2012].isna().all().all() and pred[P.year >= 2012].notna().all().all()


def test_past_best_never_uses_the_predicted_year():
    P = _panel()
    pred = pd.DataFrame(index=P.index, columns=ml.MODELS, dtype=float)
    t = P.year >= 2012
    # model a is perfect in 2013 only, b in 2012 only: 2013's pick must come from 2012 (b), not from 2013 itself
    pred.loc[t, ["a", "b", "c"]] = np.random.default_rng(1).random((t.sum(), 3))
    pred.loc[P.year == 2012, "b"] = P.loc[P.year == 2012, "fwd3"]
    pred.loc[P.year == 2013, "a"] = P.loc[P.year == 2013, "fwd3"]
    _, pick = ml.combine(P, pred)
    assert pick[2012] == "c" and pick[2013] == "b"


def test_first_cross_close_based():
    from trader.audit.styles import first_cross
    assert first_cross(np.array([0.01, -0.06, 0.07]), 0.05, 0.05) == ("stop", -0.06)
    assert first_cross(np.array([0.02, 0.051, -0.2]), 0.05, 0.05) == ("hit", 0.051)
    assert first_cross(np.array([0.02, -0.03]), 0.05, 0.05) == ("timeout", -0.03)
