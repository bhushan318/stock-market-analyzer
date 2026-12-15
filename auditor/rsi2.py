"""Pre-registered test (DECISIONS.md 0i, trial 68): RSI(2) pullback on the Nifty 50, 2006-2026.

    python -m auditor rsi2      -> AUDIT/rsi2/
"""

import json
import sqlite3

import numpy as np
import pandas as pd

from . import ROOT
from .round2 import PERIODS

OUT = ROOT / "AUDIT" / "rsi2"
CAP, SLIP, FUND_COST = 100000.0, 0.0003, 0.001
CASH_NET = 0.065 * (1 - 0.30)
STCG, LTCG, EXEMPT = 0.20, 0.125, 125000.0


def wilder_rsi(close, n=2):
    c = pd.Series(close, dtype=float)
    d = c.diff()
    up, dn = d.clip(lower=0), (-d).clip(lower=0)
    au = up.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    ad = dn.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = au / ad
    return (100 - 100 / (1 + rs)).where(ad > 0, 100.0).to_numpy()


def buy_charges(v):
    txn, sebi = 0.0000297 * v, v / 1e7
    return 0.00015 * v + txn + sebi + 0.18 * (txn + sebi)


def sell_charges(v, stt=0.00001):
    txn, sebi = 0.0000297 * v, v / 1e7
    return stt * v + txn + sebi + 0.18 * (txn + sebi) + 15.93


def signals(close):
    """-> (enter, exit_) boolean arrays evaluated at each close (no look-ahead)."""
    c = pd.Series(close, dtype=float)
    rsi = wilder_rsi(c)
    sma200 = c.rolling(200, min_periods=200).mean().to_numpy()
    sma5 = c.rolling(5, min_periods=5).mean().to_numpy()
    enter = (rsi < 10) & (c.to_numpy() > sma200)
    exit_ = c.to_numpy() > sma5
    return enter, exit_


def fy(ts):
    return ts.year if ts.month >= 4 else ts.year - 1


def simulate(dates, close, enter, exit_, i0, i1, fill=None, stt_sell=0.00001, stt_buy=0.0, max_hold=10, cap=CAP):
    """Signal at close t, trade at fill[t+1] (default: the next close). -> dict of daily equity, trades, final after tax."""
    fill = close if fill is None else fill
    cash, units, cost_basis, held, n_held = cap, 0.0, 0.0, False, 0
    fy_gain, carry, eq, trades, in_mkt = {}, [], [], [], []
    pending = None
    rate_day = (1 + CASH_NET) ** (1 / 365.25) - 1
    last_fy = fy(dates[i0])
    for t in range(i0, i1):
        # pay last FY's tax at the first session of a new FY
        f = fy(dates[t])
        if f != last_fy:
            g = fy_gain.get(last_fy, 0.0)
            while g > 0 and carry:
                use = min(g, carry[0][1]); g -= use; carry[0][1] -= use
                if carry[0][1] <= 1e-9:
                    carry.pop(0)
            if g > 0:
                cash -= STCG * g
            elif g < 0:
                carry.append([last_fy, -g])
            carry = [c for c in carry if f - c[0] <= 8]
            last_fy = f
        if pending == "buy" and not held:
            px = fill[t] * (1 + SLIP)
            v = max(cash, 0.0) / (1 + 0.00015 + stt_buy + 0.0000297 * 1.18 + 1e-7 * 1.18)
            ch = buy_charges(v) + stt_buy * v
            units, cost_basis, held, n_held = v / px, v + ch, True, 0
            cash -= v + ch
        elif pending == "sell" and held:
            px = fill[t] * (1 - SLIP)
            v = units * px
            ch = sell_charges(v, stt_sell)
            gain = v - ch - cost_basis
            fy_gain[f] = fy_gain.get(f, 0.0) + gain
            trades.append(gain)
            cash += v - ch
            units, held = 0.0, False
        pending = None
        if t > i0 and cash > 0:
            cash *= (1 + rate_day) ** (dates[t] - dates[t - 1]).days
        if held:
            n_held += 1
        eq.append(cash + units * close[t])
        in_mkt.append(held)
        if t + 1 < i1:
            if not held and enter[t]:
                pending = "buy"
            elif held and (exit_[t] or n_held >= max_hold):
                pending = "sell"
    # liquidation at the last close
    if held:
        v = units * close[i1 - 1] * (1 - SLIP)
        ch = sell_charges(v, stt_sell)
        fy_gain[last_fy] = fy_gain.get(last_fy, 0.0) + v - ch - cost_basis
        trades.append(v - ch - cost_basis)
        cash += v - ch
    g = fy_gain.get(last_fy, 0.0) - sum(c[1] for c in carry)
    cash -= STCG * max(g, 0.0)
    return {"equity": np.array(eq), "final": cash, "trades": trades, "in_market": float(np.mean(in_mkt))}


def buy_hold(dates, close, i0, i1, cap=CAP):
    px0 = close[i0] * (1 + SLIP)
    v = cap / (1 + 0.00015 + 0.0000297 * 1.18)
    u = v / px0
    eq = u * close[i0:i1]
    end = u * close[i1 - 1] * (1 - SLIP)
    end -= sell_charges(end)
    gain = end - cap
    held_days = (dates[i1 - 1] - dates[i0]).days
    tax = LTCG * max(0.0, gain - EXEMPT) if held_days > 365 else STCG * max(0.0, gain)
    return {"equity": eq, "final": end - tax}


def cagr(final, d0, d1, cap=CAP):
    return (max(final, 1.0) / cap) ** (365.25 / (d1 - d0).days) - 1


def nifty50():
    con = sqlite3.connect(ROOT / "data" / "indices.db")
    s = pd.read_sql("SELECT date, value FROM tri WHERE name = 'NIFTY 50'", con, parse_dates=["date"]).set_index("date").value.sort_index()
    days = (s.index - s.index[0]).days.to_numpy()
    return s.index, (s.to_numpy() * (1 - FUND_COST) ** (days / 365.0))


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    dates, close = nifty50()
    enter, exit_ = signals(close)
    rows = []
    for per, (s, e) in PERIODS.items():
        i0 = int(dates.searchsorted(pd.Timestamp(s)))
        i1 = len(dates) if e is None else int(dates.searchsorted(pd.Timestamp(e) + pd.Timedelta(days=1)))
        for lab, kw in (("RSI(2) pullback", {}), ("RSI(2), STT 0.1% each side (info)", {"stt_sell": 0.001, "stt_buy": 0.001})):
            r = simulate(dates, close, enter, exit_, i0, i1, **kw)
            tr = np.array(r["trades"])
            rows.append({"period": per, "variant": lab, "cagr_after_tax": cagr(r["final"], dates[i0], dates[i1 - 1]),
                         "max_dd": float((r["equity"] / np.maximum.accumulate(r["equity"]) - 1).min()),
                         "in_market": r["in_market"], "trades": len(tr), "win_rate": float((tr > 0).mean()) if len(tr) else np.nan,
                         "avg_trade_inr": float(tr.mean()) if len(tr) else np.nan})
        b = buy_hold(dates, close, i0, i1)
        rows.append({"period": per, "variant": "buy and hold", "cagr_after_tax": cagr(b["final"], dates[i0], dates[i1 - 1]),
                     "max_dd": float((b["equity"] / np.maximum.accumulate(b["equity"]) - 1).min()), "in_market": 1.0})
    R = pd.DataFrame(rows)
    get = lambda v, p: float(R[(R.variant == v) & (R.period == p)].cagr_after_tax.iloc[0])
    passed = all(get("RSI(2) pullback", p) >= get("buy and hold", p) for p in ("P1", "P2", "P3"))
    # information: real NIFTYBEES 2020-2026, next-open fills
    con = sqlite3.connect(ROOT / "data" / "market.db")
    nb = pd.read_sql("SELECT date, open, close FROM eq_daily WHERE symbol='NIFTYBEES' AND series='EQ' ORDER BY date", con,
                     parse_dates=["date"]).dropna()
    jumps = int((nb.close.pct_change().abs() > 0.15).sum())
    en, ex = signals(nb.close.to_numpy())
    d2 = pd.DatetimeIndex(nb.date)
    i0 = int(d2.searchsorted(pd.Timestamp("2021-01-01")))     # after 200 sessions of history
    r = simulate(d2, nb.close.to_numpy(), en, ex, i0, len(d2), fill=nb.open.to_numpy())
    b = buy_hold(d2, nb.close.to_numpy(), i0, len(d2))
    check = {"from": str(d2[i0].date()), "to": str(d2[-1].date()), "rsi2_cagr_after_tax": cagr(r["final"], d2[i0], d2[-1]),
             "buy_hold_cagr_after_tax": cagr(b["final"], d2[i0], d2[-1]), "trades": len(r["trades"]),
             "in_market": r["in_market"], "price_jumps_gt_15pct": jumps}
    R.to_csv(OUT / "rsi2_results.csv", index=False)
    out = {"PASS": passed, "niftybees_check": check}
    json.dump(out, open(OUT / "rsi2_summary.json", "w"), indent=1, default=float)
    pd.set_option("display.width", 250)
    print(R.round(4).to_string(index=False), flush=True)
    print(json.dumps(out, indent=1, default=float), flush=True)
    return R, out
