"""Trial 57 (DECISIONS 0g): slots, never-sell-at-a-loss, same-day vs held exits."""

import numpy as np

from auditor.neverloss import longest_run, simulate


def P(open_, high, close, prev):
    return {"open": np.array(open_, float), "high": np.array(high, float), "close": np.array(close, float),
            "prev_close": np.array(prev, float)}


def test_same_day_win_frees_slot_next_day_and_only_red_opens_bought():
    # 2 stocks, 2 days; stock 0 opens red and hits +0.2% the same day; stock 1 opens green (never bought)
    p = P([[100, 50], [100, 50]], [[100.5, 51], [100.5, 51]], [[100, 50], [100, 50]], [[101, 49], [101, 49]])
    r = simulate(p, 0, 2, capital=1e5, slots=1, slip=0)
    kinds = [t["kind"] for t in r["trades"]]
    assert kinds == ["same_day", "same_day"] and not r["full_open"].any()
    assert r["trades"][0]["pnl"] > 0


def test_never_sells_at_a_loss_and_counts_full_days():
    # stock falls and never recovers to +0.4%: held to the end, slot full on later days
    p = P([[100], [95], [90]], [[100.1], [96], [91]], [[99], [95], [90]], [[101], [99], [95]])
    r = simulate(p, 0, 3, capital=1e5, slots=1, slip=0)
    assert r["trades"] == [] and list(r["full_open"]) == [False, True, True]
    assert len(r["open_end"]) == 1 and r["open_end"][0]["pnl_if_sold"] < 0


def test_held_position_sells_at_plus_0_4_with_delivery_charges():
    p = P([[100], [99], [100]], [[100.1], [99.5], [100.5]], [[99], [99], [100]], [[101], [99], [99]])
    r = simulate(p, 0, 3, capital=1e5, slots=1, slip=0)
    t = r["trades"][0]
    assert t["kind"] == "held" and t["days"] == 2 and 100 < t["pnl"] < 200    # +Rs 400 gross minus ~Rs 240


def test_longest_run():
    assert longest_run([True, True, False, True, True, True]) == 3 and longest_run([]) == 0
