"""Pre-registered test (DECISIONS.md 0i, trials 64-67): opening-range breakout, long only, Nifty 50, 0f data.

    python -m auditor orb      -> AUDIT/orb/
"""

import json

import numpy as np
import pandas as pd

from . import ROOT
from .midday import day_bootstrap, load, net_pnl

OUT = ROOT / "AUDIT" / "orb"
SLIP, N_PLAY, RV_DAYS, P_PASS = 0.0002, 10, 10, 0.9875
TRIALS = {("A", "all"): 64, ("B", "all"): 65, ("A", "in play"): 66, ("B", "in play"): 67}


def _exit_after(bars, start, stop, stop_slip, slip=SLIP):
    """Walk bars from position `start` (inclusive); -> (exit price, reason)."""
    for k in range(start, len(bars)):
        o, l = bars["open"].iat[k], bars["low"].iat[k]
        if o <= stop:
            return o * (1 - stop_slip), "stop"
        if l <= stop:
            return stop * (1 - stop_slip), "stop"
    return bars["close"].iat[-1] * (1 - slip), "close"


def trade_a(bars, slip=SLIP, stop_slip=SLIP):
    """bars: one stock-day sorted, columns hm/open/high/low/close. -> (entry, exit, reason) or None."""
    if len(bars) < 3 or bars["hm"].iat[0] != "09:15" or bars["hm"].iat[1] != "09:20":
        return None
    if not bars["close"].iat[0] > bars["open"].iat[0]:
        return None
    entry = bars["open"].iat[1] * (1 + slip)
    ex, why = _exit_after(bars, 1, bars["low"].iat[0], stop_slip, slip)
    return entry, ex, why


def trade_b(bars, slip=SLIP, stop_slip=SLIP):
    if len(bars) < 4 or list(bars["hm"].iloc[:3]) != ["09:15", "09:20", "09:25"]:
        return None
    hi, lo = bars["high"].iloc[:3].max(), bars["low"].iloc[:3].min()
    for k in range(3, len(bars)):
        if bars["hm"].iat[k] > "14:30":
            return None
        if bars["high"].iat[k] > hi:
            entry = max(hi, bars["open"].iat[k]) * (1 + slip)
            if bars["low"].iat[k] <= lo:                     # stopped inside the entry bar (conservative)
                return entry, lo * (1 - stop_slip), "stop"
            ex, why = _exit_after(bars, k + 1, lo, stop_slip, slip)
            return entry, ex, why
    return None


def rel_volume(vol_by_day, n=RV_DAYS):
    """vol_by_day: DataFrame (days x symbols) of opening-bar volume -> today's volume / mean of the previous n days."""
    prev = vol_by_day.shift(1).rolling(n, min_periods=n).mean()
    return vol_by_day / prev


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    m, _ = load()
    import datetime as dt
    m = m[m.day <= dt.date(2026, 11, 30)].sort_values(["symbol", "ts"])
    days = sorted(m.day.unique())
    half = set(days[: len(days) // 2])
    groups = {k: g.reset_index(drop=True) for k, g in m.groupby(["symbol", "day"])}
    va = m[m.hm == "09:15"].pivot_table(index="day", columns="symbol", values="volume", aggfunc="sum")
    vb = m[m.hm.isin(["09:15", "09:20", "09:25"])].pivot_table(index="day", columns="symbol", values="volume", aggfunc="sum")
    rv = {"A": rel_volume(va.reindex(days)), "B": rel_volume(vb.reindex(days))}
    fn = {"A": trade_a, "B": trade_b}
    rng = np.random.default_rng(4600)
    res = []
    for (kind, uni), trial in TRIALS.items():
        rows = {"base": [], "stop10": []}
        for day in days:
            syms = sorted({s for (s, d) in groups if d == day})
            if uni == "in play":
                r = rv[kind].loc[day].dropna() if day in rv[kind].index else pd.Series(dtype=float)
                syms = list(r[r > 1].sort_values(ascending=False).index[:N_PLAY])
            for s in syms:
                g = groups.get((s, day))
                if g is None:
                    continue
                for lab, ss in (("base", SLIP), ("stop10", 0.001)):
                    t = fn[kind](g, SLIP, ss)
                    if t is not None:
                        e, x, why = t
                        rows[lab].append({"day": day, "symbol": s, "reason": why, "ret": x / e - 1, "pnl": net_pnl(e, x, 1e5)})
        T = pd.DataFrame(rows["base"])
        T10 = pd.DataFrame(rows["stop10"])
        by_day = [g.pnl.to_numpy() for _, g in T.groupby("day")]
        yr = np.array([sum(p[rng.choice(len(p), min(5, len(p)), replace=False)].sum()
                           for p in (by_day[k] for k in rng.integers(0, len(by_day), 250))) for _ in range(10000)])
        h1, h2 = T[T.day.isin(half)].pnl.mean(), T[~T.day.isin(half)].pnl.mean()
        pb = day_bootstrap(T[["day", "pnl"]])
        row = {"trial": trial, "rule": kind, "universe": uni, "trades": len(T), "trade_days": T.day.nunique(),
               "win_rate": float((T.pnl > 0).mean()), "stopped": float((T.reason == "stop").mean()),
               "avg_move_pct": float(T.ret.mean() * 100), "avg_win": float(T.pnl[T.pnl > 0].mean()),
               "avg_loss": float(T.pnl[T.pnl <= 0].mean()), "avg_per_trade": float(T.pnl.mean()),
               "half1": float(h1), "half2": float(h2), "p_boot": pb, "mc_min": float(yr.min()), "mc_median": float(np.median(yr)),
               "mc_max": float(yr.max()), "avg_per_trade_stop_slip_0.10": float(T10.pnl.mean())}
        row["PASS"] = bool(h1 > 0 and h2 > 0 and pb >= P_PASS and row["mc_median"] > 0)
        res.append(row)
        print(f"  {trial} ORB {kind} {uni}: {len(T)} trades on {row['trade_days']} days, win {row['win_rate']:.0%}, stopped {row['stopped']:.0%}, "
              f"avg move {row['avg_move_pct']:+.2f}%, avg ₹{row['avg_per_trade']:+.0f} (win {row['avg_win']:+.0f} / loss {row['avg_loss']:+.0f}), "
              f"halves {h1:+.0f}/{h2:+.0f}, P>0 {pb:.1%}, MC year min/median/max ₹{yr.min():+,.0f} / {np.median(yr):+,.0f} / {yr.max():+,.0f}; "
              f"stop slip 0.10%: ₹{row['avg_per_trade_stop_slip_0.10']:+.0f} -> {'PASS' if row['PASS'] else 'FAIL'}", flush=True)
    R = pd.DataFrame(res)
    R.to_csv(OUT / "orb_results.csv", index=False)
    json.dump({"any_pass": bool(R.PASS.any()), "days": len(days)}, open(OUT / "orb_summary.json", "w"))
    return R
