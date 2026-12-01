"""Pre-registered test (DECISIONS.md 0h, trials 58-63): pick 10 "growing" Nifty 50 stocks at 12:15, on the 0f data.

    python -m auditor select10      -> AUDIT/select10/
"""

import json
import math

import numpy as np
import pandas as pd

from . import ROOT
from .midday import DATA, build_trades, day_bootstrap, intraday_charges, load, net_pnl, trade
from .neverloss import delivery_buy_charges, delivery_sell_charges, longest_run

OUT = ROOT / "AUDIT" / "select10"
N_PICK, SAME, HELD, SLIP, CAP, SLOTS = 10, 0.002, 0.004, 0.0002, 500000.0, 5
P_PASS = 0.992
RULES = {"S1 strong today": 58, "S2 rising trend": 59, "S3 strong sector": 60}
RULES_Y = {"S1 strong today": 61, "S2 rising trend": 62, "S3 strong sector": 63}


# ---------------------------------------------------------------- selection (pure)

def pick_strong_today(morning, n=N_PICK):
    """morning: Series symbol -> (12:15 open / previous close - 1)."""
    return list(morning.dropna().sort_values(ascending=False, kind="stable").index[:n])


def pick_rising_trend(ret20, above, n=N_PICK):
    """ret20: Series symbol -> 20-session return to the previous close; above: Series of bool (prev close > 20-day avg)."""
    ok = ret20[above.reindex(ret20.index).fillna(False).astype(bool)].dropna()
    return list(ok.sort_values(ascending=False, kind="stable").index[:n])


def pick_strong_sector(morning, sector, n=N_PICK):
    m = morning.dropna()
    sec = sector.reindex(m.index)
    order = m.groupby(sec).mean().sort_values(ascending=False, kind="stable").index
    out = []
    for s in order:
        out += list(m[sec == s].sort_values(ascending=False, kind="stable").index)
        if len(out) >= n:
            break
    return out[:n]


def trend_tables(d):
    """Daily bars -> {(symbol, day): (ret20, above)} using closes up to the PREVIOUS session only."""
    out = {}
    for s, g in d.sort_values("day").groupby("symbol"):
        c = g["close"].to_numpy(float)
        days = list(g["day"])
        for k in range(21, len(days)):
            prev = c[k - 21:k]                     # 21 closes ending at the previous session
            out[(s, days[k])] = (prev[-1] / prev[0] - 1, prev[-1] > prev[1:].mean())
    return out


# ---------------------------------------------------------------- portfolio Y (pure)

def simulate_y(days, picks, info, i0, capital=CAP, slots=SLOTS, slip=SLIP):
    """picks: {day: [symbols in order]}; info: {(symbol, day): dict(entry_open, high_after, day_high, close)}.
    -> dict(value, full_open, trades, open_end, final)."""
    cash, pos = capital, {}
    last_close, value, full_open, trades = {}, [], [], []
    for i in range(i0, len(days)):
        day = days[i]
        for (s, dd), x in ((k, v) for k, v in info.items() if k[1] == day):
            last_close[s] = x["close"]
        for s in [s for s, p in pos.items() if p["i"] < i]:
            p, x = pos[s], info.get((s, day))
            tp = p["entry"] * (1 + HELD)
            if x is not None and x["day_high"] >= tp:
                v = p["sh"] * tp * (1 - slip)
                cash += v - delivery_buy_charges(p["sh"] * p["entry"]) - delivery_sell_charges(v)
                trades.append({"kind": "held", "days": i - p["i"],
                               "pnl": v - delivery_buy_charges(p["sh"] * p["entry"]) - delivery_sell_charges(v) - p["sh"] * p["entry"]})
                del pos[s]
        free = slots - len(pos)
        full_open.append(free == 0)
        today = []
        for s in picks.get(day, []):
            if free <= 0:
                break
            x = info.get((s, day))
            if s in pos or x is None:
                continue
            entry = x["entry_open"] * (1 + slip)
            sh = math.floor((cash / free) / entry)
            if sh <= 0:
                continue
            cash -= sh * entry
            pos[s] = {"entry": entry, "sh": sh, "i": i}
            today.append(s)
            free -= 1
        for s in today:
            p, x = pos[s], info[(s, day)]
            tp = p["entry"] * (1 + SAME)
            if x["high_after"] >= tp:
                v = p["sh"] * tp
                ch = intraday_charges(p["sh"] * p["entry"], v)
                cash += v - ch
                trades.append({"kind": "same_day", "days": 0, "pnl": v - ch - p["sh"] * p["entry"]})
                del pos[s]
        value.append(cash + sum(p["sh"] * last_close.get(s, p["entry"]) for s, p in pos.items()))
    liq, end = cash, []
    for s, p in pos.items():
        v = p["sh"] * last_close.get(s, p["entry"])
        pnl = v - delivery_buy_charges(p["sh"] * p["entry"]) - delivery_sell_charges(v) - p["sh"] * p["entry"]
        liq += v - delivery_buy_charges(p["sh"] * p["entry"]) - delivery_sell_charges(v)
        end.append({"symbol": s, "days_held": len(days) - 1 - p["i"], "ret": v / (p["sh"] * p["entry"]) - 1, "pnl_if_sold": pnl})
    return {"value": np.array(value), "full_open": np.array(full_open), "trades": trades, "open_end": end, "final": liq}


# ---------------------------------------------------------------- run

def run():
    OUT.mkdir(parents=True, exist_ok=True)
    m, d = load()
    U, W, _ = build_trades(m, d)
    days = sorted(U.day.unique())
    sector = pd.read_csv(DATA / "nifty50_list.csv").set_index("Symbol")["Industry"]
    tt = trend_tables(d)
    picks = {r: {} for r in RULES}
    for day, g in U.groupby("day"):
        g = g.set_index("symbol")
        morning = g.entry_raw / g.prev_close - 1
        r20 = pd.Series({s: tt.get((s, day), (np.nan, False))[0] for s in g.index})
        ab = pd.Series({s: tt.get((s, day), (np.nan, False))[1] for s in g.index})
        picks["S1 strong today"][day] = pick_strong_today(morning)
        picks["S2 rising trend"][day] = pick_rising_trend(r20, ab)
        picks["S3 strong sector"][day] = pick_strong_sector(morning, sector)
    # per stock-day info for portfolio Y (entry at 12:15, highs after entry, day high, last close)
    info = {}
    for (s, day), g in m[m.day.isin(days)].groupby(["symbol", "day"]):
        g = g.sort_values("ts")
        aft = g[g.hm >= "12:15"]
        if len(aft) == 0 or aft.hm.iloc[0] != "12:15":
            continue
        info[(s, day)] = {"entry_open": float(aft.open.iloc[0]), "high_after": float(aft.high.max()),
                          "day_high": float(g.high.max()), "close": float(g.close.iloc[-1])}
    half = set(days[: len(days) // 2])
    rng = np.random.default_rng(4500)
    res = []
    for rule, trial in RULES.items():
        tr = []
        for day, syms in picks[rule].items():
            for s in syms:
                e, x, why = trade(W[(s, day)], SAME, None)
                tr.append({"day": day, "symbol": s, "reason": why, "pnl": net_pnl(e, x, 1e5)})
        T = pd.DataFrame(tr)
        by_day = [g.pnl.to_numpy() for _, g in T.groupby("day")]
        yr = np.array([sum(p[rng.choice(len(p), min(5, len(p)), replace=False)].sum()
                           for p in (by_day[k] for k in rng.integers(0, len(by_day), 250))) for _ in range(10000)])
        h1, h2 = T[T.day.isin(half)].pnl.mean(), T[~T.day.isin(half)].pnl.mean()
        pb = day_bootstrap(T[["day", "pnl"]])
        row = {"trial": trial, "exit": "X sell at 2:15", "rule": rule, "trades": len(T), "win_rate": float((T.pnl > 0).mean()),
               "avg_win": float(T.pnl[T.pnl > 0].mean()), "avg_loss": float(T.pnl[T.pnl <= 0].mean()),
               "avg_per_trade": float(T.pnl.mean()), "half1": float(h1), "half2": float(h2), "p_boot": pb,
               "mc_min": float(yr.min()), "mc_median": float(np.median(yr)), "mc_max": float(yr.max()),
               "mc_share_years_profit": float((yr > 0).mean())}
        row["PASS"] = bool(h1 > 0 and h2 > 0 and pb >= P_PASS and row["mc_median"] > 0)
        res.append(row)
        print(f"  {trial} X {rule}: {len(T)} trades, win {row['win_rate']:.0%}, avg ₹{row['avg_per_trade']:+.0f}, "
              f"halves {h1:+.0f}/{h2:+.0f}, P>0 {pb:.1%}, MC year min/median/max ₹{yr.min():+,.0f} / {np.median(yr):+,.0f} / {yr.max():+,.0f} "
              f"-> {'PASS' if row['PASS'] else 'FAIL'}", flush=True)
    for rule, trial in RULES_Y.items():
        rows = []
        for i0 in range(len(days) - 1):
            r = simulate_y(days, picks[rule], info, i0)
            b0 = [s for s in sector.index if (s, days[i0]) in info and (s, days[-1]) in info]
            bench = CAP / len(b0) * sum(info[(s, days[-1])]["close"] / info[(s, days[i0])]["entry_open"] for s in b0)
            v = r["value"]
            rows.append({"start": days[i0], "profit": r["final"] - CAP, "bench_profit": bench - CAP,
                         "days_no_free_slot": float(r["full_open"].mean()), "longest_no_free_slot": longest_run(r["full_open"]),
                         "trades": len(r["trades"]), "worst_fall": float((v / np.maximum.accumulate(v) - 1).min()),
                         "open_at_end": len(r["open_end"]), "worst_open_ret": float(min([x["ret"] for x in r["open_end"]], default=0))})
        Y = pd.DataFrame(rows)
        Y.to_csv(OUT / f"y_{trial}.csv", index=False)
        row = {"trial": trial, "exit": "Y Rs 5 lakh never-sell", "rule": rule, "trades": int(Y.trades.iloc[0]),
               "start_min": float(Y.profit.min()), "start_median": float(Y.profit.median()), "start_max": float(Y.profit.max()),
               "share_beats_bench": float((Y.profit > Y.bench_profit).mean()), "bench_median": float(Y.bench_profit.median()),
               "days_no_free_slot_max": float(Y.days_no_free_slot.max()), "longest_no_free_slot": int(Y.longest_no_free_slot.max()),
               "worst_open_ret": float(Y.worst_open_ret.min())}
        row["PASS"] = bool(row["start_median"] > 0 and row["share_beats_bench"] >= 0.80)
        res.append(row)
        print(f"  {trial} Y {rule}: profit over start days min/median/max ₹{row['start_min']:+,.0f} / {row['start_median']:+,.0f} / "
              f"{row['start_max']:+,.0f} (buy-and-hold median ₹{row['bench_median']:+,.0f}); beats it {row['share_beats_bench']:.0%}; "
              f"all slots stuck up to {row['days_no_free_slot_max']:.0%} of days ({row['longest_no_free_slot']} in a row) "
              f"-> {'PASS' if row['PASS'] else 'FAIL'}", flush=True)
    R = pd.DataFrame(res)
    R.to_csv(OUT / "select10_results.csv", index=False)
    json.dump({"any_pass": bool(R.PASS.any()), "days": len(days)}, open(OUT / "select10_summary.json", "w"))
    return R
