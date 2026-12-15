"""Pre-registered test (DECISIONS.md 0g as amended, trial 57): ₹5 lakh, 5 daily scalps, never sell at a loss,
on the 60-day Yahoo 5-minute Nifty 50 set (from `python -m auditor midday fetch`).

    python -m auditor neverloss     -> AUDIT/neverloss/
"""

import json
import math

import numpy as np
import pandas as pd

from . import ROOT
from .midday import intraday_charges, load

OUT = ROOT / "AUDIT" / "neverloss"
CAPITAL, SLOTS, SLIP = 500000.0, 5, 0.0002
SAME_DAY, HELD = 0.002, 0.004


def delivery_buy_charges(v):
    txn, sebi = 0.0000297 * v, v / 1e7
    return 0.001 * v + 0.00015 * v + txn + sebi + 0.18 * (txn + sebi)


def delivery_sell_charges(v):
    txn, sebi = 0.0000297 * v, v / 1e7
    return 0.001 * v + txn + sebi + 0.18 * (txn + sebi) + 15.93


def daily_bars(m, d, last_day):
    """5-minute bars -> per stock-day open (first bar), high, low, close (last bar); previous close from daily bars.
    Days need the 09:15 bar and a last bar at 15:15 or later (Yahoo's bars before 2026-10-12 stop at 15:15)."""
    g = m[m.day <= last_day].sort_values("ts").groupby(["symbol", "day"])
    D = g.agg(open=("open", "first"), high=("high", "max"), low=("low", "min"), close=("close", "last"),
              first=("hm", "first"), last=("hm", "last")).reset_index()
    D = D[(D["first"] == "09:15") & (D["last"] >= "15:15")]
    prev = {}
    for s, x in d.sort_values("day").groupby("symbol"):
        days, closes = list(x["day"]), list(x["close"])
        prev.update({(s, days[k]): closes[k - 1] for k in range(1, len(days))})
    D["prev_close"] = [prev.get((s, dd), np.nan) for s, dd in zip(D.symbol, D.day)]
    days = sorted(D.day.unique())
    syms = sorted(D.symbol.unique())
    piv = {k: D.pivot(index="day", columns="symbol", values=k).reindex(index=days, columns=syms).to_numpy(float)
           for k in ("open", "high", "close", "prev_close")}
    return days, syms, piv


def simulate(P, i0, i1, capital=CAPITAL, slots=SLOTS, same=SAME_DAY, held=HELD, slip=SLIP):
    """P: dict of (days x stocks) arrays open/high/close/prev_close. Runs sessions i0..i1-1.
    -> dict: daily marked value, days with no free slot at the open, trades, open positions at the end."""
    O, H, C, PC = P["open"], P["high"], P["close"], P["prev_close"]
    cash, pos = capital, {}                      # j -> {entry, sh, day, cost}
    value, full_open, trades = [], [], []
    lastC = np.full(O.shape[1], np.nan)
    for i in range(i0, i1):
        lastC = np.where(np.isnan(C[i]), lastC, C[i])
        # (1) positions from earlier days: limit sell at +held
        for j in [j for j, p in pos.items() if p["day"] < i]:
            p = pos[j]
            tp = p["entry"] * (1 + held)
            if not np.isnan(H[i, j]) and H[i, j] >= tp:
                v = p["sh"] * tp * (1 - slip)
                ch = delivery_buy_charges(p["sh"] * p["entry"]) + delivery_sell_charges(v)
                cash += v - ch
                trades.append({"kind": "held", "days": i - p["day"], "pnl": v - ch - p["sh"] * p["entry"]})
                del pos[j]
        # (2) buys at the open into slots free at the open
        free = slots - len(pos)
        full_open.append(free == 0)
        bought_today = []
        if free > 0:
            gap = O[i] / PC[i] - 1
            cand = [j for j in np.argsort(gap) if gap[j] < 0 and j not in pos and np.isfinite(gap[j])]
            for j in cand[:free]:
                budget = cash / (slots - len(pos))
                entry = O[i, j] * (1 + slip)
                sh = math.floor(budget / entry)
                if sh <= 0:
                    continue
                cash -= sh * entry
                pos[j] = {"entry": entry, "sh": sh, "day": i}
                bought_today.append(j)
        # (3) same-day exit at +same, intraday charges; otherwise held as delivery
        for j in bought_today:
            p = pos[j]
            tp = p["entry"] * (1 + same)
            if H[i, j] >= tp:
                v = p["sh"] * tp
                ch = intraday_charges(p["sh"] * p["entry"], v)
                cash += v - ch
                trades.append({"kind": "same_day", "days": 0, "pnl": v - ch - p["sh"] * p["entry"]})
                del pos[j]
        mv = sum(p["sh"] * lastC[j] for j, p in pos.items())
        value.append(cash + mv)
    end = []
    liq = cash
    for j, p in pos.items():
        v = p["sh"] * lastC[j]
        ch = delivery_buy_charges(p["sh"] * p["entry"]) + delivery_sell_charges(v)
        liq += v - ch
        end.append({"j": j, "days_held": i1 - 1 - p["day"], "ret": lastC[j] / p["entry"] - 1,
                    "pnl_if_sold": v - ch - p["sh"] * p["entry"]})
    return {"value": np.array(value), "full_open": np.array(full_open), "trades": trades, "open_end": end,
            "final": liq, "cash_end": cash}


def longest_run(mask):
    best = cur = 0
    for x in mask:
        cur = cur + 1 if x else 0
        best = max(best, cur)
    return best


def benchmark(P, i0, i1, capital=CAPITAL):
    """Equal split across the stocks trading at the start day's open, held to the last close."""
    O, C = P["open"][i0], P["close"]
    ok = np.isfinite(O) & np.isfinite(C[i1 - 1])
    return float(capital / ok.sum() * (C[i1 - 1, ok] / O[ok]).sum())


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    m, d = load()
    import datetime as dt
    days, syms, P = daily_bars(m, d, dt.date(2026, 11, 30))
    n = len(days)
    rows = []
    for s in range(n - 1):
        r = simulate(P, s, n)
        T = pd.DataFrame(r["trades"]) if r["trades"] else pd.DataFrame(columns=["kind", "days", "pnl"])
        v = r["value"]
        b = benchmark(P, s, n)
        rows.append({"start": days[s], "sessions": n - s, "final": r["final"], "profit": r["final"] - CAPITAL,
                     "bench_final": b, "bench_profit": b - CAPITAL, "beats_bench": r["final"] > b,
                     "days_no_free_slot": float(r["full_open"].mean()), "longest_no_free_slot": longest_run(r["full_open"]),
                     "trades": len(T), "same_day_wins": int((T.kind == "same_day").sum()), "held_wins": int((T.kind == "held").sum()),
                     "profit_realised": float(T.pnl.sum()), "worst_fall": float((v / np.maximum.accumulate(v) - 1).min()),
                     "lowest_value": float(v.min()), "open_at_end": len(r["open_end"]),
                     "open_loss_if_sold": float(sum(x["pnl_if_sold"] for x in r["open_end"])),
                     "worst_open_ret": float(min([x["ret"] for x in r["open_end"]], default=0.0)),
                     "longest_held_open": int(max([x["days_held"] for x in r["open_end"]], default=0)),
                     "longest_held_closed": int(T.days.max()) if len(T) else 0})
    R = pd.DataFrame(rows)
    R.to_csv(OUT / "neverloss_by_start.csv", index=False)
    full = R.iloc[0]
    worst = R.loc[R.profit.idxmin()]
    share = float(R.beats_bench.mean())
    passed = bool(share >= 0.80 and R.profit.min() >= R.bench_profit.min())
    out = {"days": n, "first": str(days[0]), "last": str(days[-1]), "share_starts_beating_bench": share,
           "worst_start_profit": float(R.profit.min()), "bench_worst_start_profit": float(R.bench_profit.min()),
           "PASS": passed, "full": full.to_dict(), "worst": worst.to_dict()}
    json.dump(out, open(OUT / "neverloss_summary.json", "w"), indent=1, default=str)
    pd.set_option("display.width", 250)
    cols = ["start", "sessions", "profit", "bench_profit", "days_no_free_slot", "longest_no_free_slot", "trades",
            "same_day_wins", "held_wins", "worst_fall", "open_at_end", "open_loss_if_sold", "worst_open_ret", "longest_held_open"]
    print(R[cols].round(3).to_string(index=False), flush=True)
    print(json.dumps({k: v for k, v in out.items() if k not in ("full", "worst")}, indent=1, default=str), flush=True)
    return R, out
