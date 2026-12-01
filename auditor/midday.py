"""Pre-registered screen (DECISIONS.md 0f, trials 43-54): midday Nifty 50 scalps on Yahoo 5-minute bars.

    python -m auditor midday fetch     -> data/intraday/nifty50_5m.csv + nifty50_1d.csv (Yahoo, last 60 days)
    python -m auditor midday run       -> AUDIT/midday/

Rules and pass criteria are fixed in DECISIONS.md 0f; this module only applies them.
"""

import io
import json
import time

import numpy as np
import pandas as pd
import requests

from . import ROOT

OUT = ROOT / "AUDIT" / "midday"
DATA = ROOT / "data" / "intraday"
N50_URL = "https://www.niftyindices.com/IndexConstituent/ind_nifty50list.csv"
ENTRY, LAST = "12:15", "14:10"
SLIP = 0.0002
TARGETS, STOPS, RULES = (0.001, 0.002), (None, 0.003), ("a all", "b opened red", "c down 1%+ at entry")
SIZES = (100000.0, 1000000.0)
N_BOOT, SEED, P_PASS = 10000, 4300, 0.996


# ---------------------------------------------------------------- pure parts

def intraday_charges(buy_value, sell_value):
    """Zerodha intraday equity, one round trip (DECISIONS 0f)."""
    brok = min(20.0, 0.0003 * buy_value) + min(20.0, 0.0003 * sell_value)
    txn = 0.0000297 * (buy_value + sell_value)
    sebi = 10.0 / 1e7 * (buy_value + sell_value)
    gst = 0.18 * (brok + txn + sebi)
    return brok + txn + sebi + gst + 0.00025 * sell_value + 0.00003 * buy_value


def trade(bars, target, stop, slip=SLIP):
    """bars: DataFrame of the window (12:15 .. 14:10 bars) with open/high/low/close.
    -> (entry, exit, reason). Stop wins when target and stop fall in the same bar."""
    entry = float(bars["open"].iloc[0]) * (1 + slip)
    tp = entry * (1 + target)
    sp = entry * (1 - stop) if stop else None
    for h, l in zip(bars["high"].to_numpy(), bars["low"].to_numpy()):
        if sp is not None and l <= sp:
            return entry, sp * (1 - slip), "stop"
        if h >= tp:
            return entry, tp, "target"
    return entry, float(bars["close"].iloc[-1]) * (1 - slip), "time"


def net_pnl(entry, exit_, size):
    sh = size / entry
    return sh * (exit_ - entry) - intraday_charges(size, sh * exit_)


def clean_day(d):
    """True if a stock-day's bars look sane (DECISIONS 0f)."""
    if (d[["open", "high", "low", "close"]] <= 0).any().any() or (d.high < d.low).any():
        return False
    c = d["close"].to_numpy()
    return not (len(c) > 1 and (np.abs(c[1:] / c[:-1] - 1) > 0.10).any())


def day_bootstrap(per_day, n=N_BOOT, seed=SEED):
    """per_day: DataFrame with columns day, pnl (one row per trade). Resample days -> P(mean pnl per trade > 0)."""
    g = per_day.groupby("day").pnl.agg(["sum", "count"])
    s, c = g["sum"].to_numpy(), g["count"].to_numpy()
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(g), (n, len(g)))
    means = s[idx].sum(1) / np.maximum(c[idx].sum(1), 1)
    return float((means > 0).mean())


# ---------------------------------------------------------------- data

def nifty50():
    r = requests.get(N50_URL, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    DATA.mkdir(parents=True, exist_ok=True)
    df.to_csv(DATA / "nifty50_list.csv", index=False)
    return sorted(df["Symbol"].str.strip())


def fetch():
    import yfinance as yf
    syms = nifty50()
    tick = [s + ".NS" for s in syms]
    frames = {}
    for interval, period, name in (("5m", "60d", "nifty50_5m.csv"), ("1d", "6mo", "nifty50_1d.csv")):
        for k in range(3):
            try:
                df = yf.download(tick, period=period, interval=interval, group_by="ticker", auto_adjust=False,
                                 prepost=False, threads=False, progress=False, timeout=60)
                break
            except Exception as e:  # noqa: BLE001
                print(f"  retry {k + 1}: {type(e).__name__}", flush=True)
                time.sleep(5 * 2 ** k)
        else:
            raise RuntimeError(f"Yahoo {interval} download failed")
        rows = []
        for t in tick:
            if t not in df.columns.get_level_values(0):
                continue
            d = df[t].dropna(how="all").reset_index()
            d.columns = [str(c).lower() for c in d.columns]
            d = d.rename(columns={"datetime": "ts", "date": "ts"})
            d["symbol"] = t[:-3]
            rows.append(d[["ts", "symbol", "open", "high", "low", "close", "volume"]])
        out = pd.concat(rows)
        out.to_csv(DATA / name, index=False)
        frames[interval] = out
        print(f"  {interval}: {out.symbol.nunique()} symbols, {len(out)} rows, {out.ts.min()} -> {out.ts.max()}", flush=True)
        time.sleep(2)
    return frames


# ---------------------------------------------------------------- run

def load():
    m = pd.read_csv(DATA / "nifty50_5m.csv")
    m["ts"] = pd.to_datetime(m["ts"], utc=True).dt.tz_convert("Asia/Kolkata")
    m["day"] = m.ts.dt.date
    m["hm"] = m.ts.dt.strftime("%H:%M")
    d = pd.read_csv(DATA / "nifty50_1d.csv")
    d["day"] = pd.to_datetime(d["ts"]).dt.date
    return m, d


def build_trades(m, d):
    """-> DataFrame of stock-days usable for the test with entry-rule flags and the window bars."""
    prev = {}
    for s, g in d.sort_values("day").groupby("symbol"):
        days, closes = list(g["day"]), list(g["close"])
        prev[s] = {days[k]: closes[k - 1] for k in range(1, len(days))}
    need = pd.date_range("2000-01-01 " + ENTRY, "2000-01-01 " + LAST, freq="5min").strftime("%H:%M").tolist()
    rows, windows = [], {}
    dropped = {"no_prev_close": 0, "missing_bars": 0, "bad_prints": 0}
    for (s, day), g in m.groupby(["symbol", "day"]):
        pc = prev.get(s, {}).get(day)
        if pc is None or not np.isfinite(pc):
            dropped["no_prev_close"] += 1
            continue
        w = g[g.hm.isin(need)].sort_values("ts")
        if list(w.hm) != need:
            dropped["missing_bars"] += 1
            continue
        if not clean_day(g.sort_values("ts")):
            dropped["bad_prints"] += 1
            continue
        first_open = float(g.sort_values("ts")["open"].iloc[0])
        e = float(w["open"].iloc[0])
        rows.append({"symbol": s, "day": day, "prev_close": pc, "open": first_open, "entry_raw": e,
                     "b opened red": first_open < pc, "c down 1%+ at entry": e <= pc * 0.99, "a all": True})
        windows[(s, day)] = w[["open", "high", "low", "close"]].reset_index(drop=True)
    return pd.DataFrame(rows), windows, dropped


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    m, d = load()
    U, W, dropped = build_trades(m, d)
    days = sorted(U.day.unique())
    half = set(days[: len(days) // 2])
    print(f"  stock-days {len(U)}, days {len(days)} ({days[0]} -> {days[-1]}), dropped {dropped}", flush=True)
    res, trades_all = [], []
    trial = 43
    for t in TARGETS:
        for sl in STOPS:
            for rule in RULES:
                sub = U[U[rule]]
                tr = []
                for r in sub.itertuples(index=False):
                    entry, ex, why = trade(W[(r.symbol, r.day)], t, sl)
                    tr.append({"day": r.day, "symbol": r.symbol, "reason": why, "ret_gross": ex / entry - 1,
                               **{f"pnl_{int(z)}": net_pnl(entry, ex, z) for z in SIZES}})
                T = pd.DataFrame(tr)
                T["pnl"] = T["pnl_100000"]
                h1, h2 = T[T.day.isin(half)], T[~T.day.isin(half)]
                pboot = day_bootstrap(T[["day", "pnl"]]) if len(T) else 0.0
                row = {"trial": trial, "target": t, "stop": sl or 0.0, "rule": rule, "trades": len(T),
                       "win_rate_net": float((T.pnl > 0).mean()), "target_hit": float((T.reason == "target").mean()),
                       "stop_hit": float((T.reason == "stop").mean()), "time_exit": float((T.reason == "time").mean()),
                       "avg_gross_pct": float(T.ret_gross.mean() * 100),
                       "avg_net_inr_1L": float(T.pnl.mean()), "avg_net_inr_10L": float(T.pnl_1000000.mean()),
                       "avg_win_inr_1L": float(T.pnl[T.pnl > 0].mean()), "avg_loss_inr_1L": float(T.pnl[T.pnl <= 0].mean()),
                       "half1_avg_inr": float(h1.pnl.mean()), "half2_avg_inr": float(h2.pnl.mean()),
                       "total_inr_1L": float(T.pnl.sum()), "p_boot_gt0": pboot}
                row["PASS"] = bool(row["half1_avg_inr"] > 0 and row["half2_avg_inr"] > 0 and pboot >= P_PASS)
                res.append(row)
                T["trial"] = trial
                trades_all.append(T)
                print(f"  trial {trial} target {t:.1%} stop {sl or 0:.1%} {rule}: {len(T)} trades, win {row['win_rate_net']:.0%}, "
                      f"avg net ₹{row['avg_net_inr_1L']:+.0f} per ₹1L (₹10L: {row['avg_net_inr_10L']:+.0f}), "
                      f"halves {row['half1_avg_inr']:+.0f}/{row['half2_avg_inr']:+.0f}, P>0 {pboot:.1%} -> "
                      f"{'PASS' if row['PASS'] else 'FAIL'}", flush=True)
                trial += 1
    R = pd.DataFrame(res)
    R.to_csv(OUT / "midday_results.csv", index=False)
    pd.concat(trades_all).to_csv(OUT / "midday_trades.csv", index=False)
    # context: buy at 12:15 and hold to 14:15 with no target/stop (every stock)
    base = [net_pnl(*trade(W[(r.symbol, r.day)], 9.9, None)[:2], 100000.0) for r in U.itertuples(index=False)]
    gross = [trade(W[(r.symbol, r.day)], 9.9, None) for r in U.itertuples(index=False)]
    ctx = {"days": len(days), "first_day": str(days[0]), "last_day": str(days[-1]), "stock_days": len(U), "dropped": dropped,
           "hold_1215_1415_avg_gross_pct": float(np.mean([x[1] / x[0] - 1 for x in gross]) * 100),
           "hold_1215_1415_abs_move_median_pct": float(np.median([abs(x[1] / x[0] - 1) for x in gross]) * 100),
           "hold_1215_1415_avg_net_inr_1L": float(np.mean(base)),
           "charges_round_trip_1L": intraday_charges(1e5, 1e5), "charges_round_trip_10L": intraday_charges(1e6, 1e6),
           "any_pass": bool(R.PASS.any())}
    json.dump(ctx, open(OUT / "midday_context.json", "w"), indent=1, default=str)
    print(json.dumps(ctx, indent=1, default=str), flush=True)
    return R, ctx
