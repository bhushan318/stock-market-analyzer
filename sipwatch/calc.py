"""Pure calculations: XIRR, FIFO tax lots, realised gains by financial year, harvest plan, tracking, falls,
switch cost, rebalancing drift. No I/O."""

import math
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd


def _d(x):
    return x if isinstance(x, date) else date.fromisoformat(str(x)[:10])


def fy_of(d):
    d = _d(d)
    return d.year if d.month >= 4 else d.year - 1      # FY 2026-27 -> 2026


# ---------------------------------------------------------------- XIRR

def xirr(flows, guess=0.1):
    """flows: [(date, amount)] with investments negative and the current value positive -> annual rate
    (None when undefined). Newton's method with a bisection fallback."""
    flows = sorted((_d(d), float(a)) for d, a in flows if a)
    if len(flows) < 2 or all(a >= 0 for _, a in flows) or all(a <= 0 for _, a in flows):
        return None
    t0 = flows[0][0]
    ts = np.array([(d - t0).days / 365.0 for d, _ in flows])
    cs = np.array([a for _, a in flows])
    f = lambda r: float((cs / (1 + r) ** ts).sum())  # noqa: E731
    df = lambda r: float((-ts * cs / (1 + r) ** (ts + 1)).sum())  # noqa: E731
    r = guess
    for _ in range(100):
        try:
            v, dv = f(r), df(r)
        except (OverflowError, ZeroDivisionError, FloatingPointError):
            break
        if dv == 0 or not math.isfinite(v):
            break
        nr = r - v / dv
        if nr <= -0.9999 or not math.isfinite(nr):
            break
        if abs(nr - r) < 1e-10:
            return nr
        r = nr
    lo, hi = -0.9999, 10.0
    if f(lo) * f(hi) > 0:
        return None
    for _ in range(300):
        mid = (lo + hi) / 2
        if f(lo) * f(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


# ---------------------------------------------------------------- FIFO lots

@dataclass
class Lot:
    date: date
    units: float
    nav: float          # cost per unit (purchase amount / units, so stamp duty is in the cost)


def fifo(txns, lt_days=365):
    """txns: dicts with date, units (+ buy / - redemption), amount, nav (one scheme), in any order.
    -> (open lots, realised list of {date, units, gain, term, fy}). Redemption proceeds = units x nav."""
    lots, realised = [], []
    for t in sorted(txns, key=lambda x: (str(x["date"]), -x["units"])):
        d, u = _d(t["date"]), float(t["units"])
        if u > 0:
            cost = float(t["amount"]) / u if t.get("amount") else float(t["nav"])
            lots.append(Lot(d, u, cost))
            continue
        need, px = -u, float(t["nav"])
        while need > 1e-9:
            if not lots:
                raise ValueError(f"redemption on {d} exceeds units held")
            lot = lots[0]
            take = min(need, lot.units)
            term = "LT" if (d - lot.date).days > lt_days else "ST"
            realised.append({"date": d, "units": take, "gain": take * (px - lot.nav), "term": term, "fy": fy_of(d),
                             "bought": lot.date})
            lot.units -= take
            need -= take
            if lot.units <= 1e-9:
                lots.pop(0)
    return lots, realised


def realised_lt_in_fy(realised, fy):
    return sum(r["gain"] for r in realised if r["fy"] == fy and r["term"] == "LT")


def harvest_plan(lots, nav, on, exempt_left, lt_days=365, exit_load_days=0, exit_load=0.0):
    """Units to redeem (oldest long-term lots first) so the realised long-term gain is as close as possible to
    `exempt_left` without exceeding it. Lots inside the exit-load period or with no gain are skipped.
    -> dict with rows [{bought, units, cost_nav, gain}], units, amount, gain, skipped notes."""
    on = _d(on)
    rows, left, units, gain, notes = [], max(0.0, exempt_left), 0.0, 0.0, []
    for lot in lots:
        age = (on - lot.date).days
        if age <= lt_days:
            break                                   # FIFO: later lots are younger
        if exit_load and age <= exit_load_days:
            notes.append(f"lot {lot.date} inside the exit-load period")
            continue
        per = nav - lot.nav
        if per <= 0:
            notes.append(f"lot {lot.date} has no gain")
            continue
        if left <= 0:
            break
        take = min(lot.units, left / per)
        take = math.floor(take * 1000) / 1000       # units to 3 decimals, rounded down
        if take <= 0:
            break
        g = take * per
        rows.append({"bought": lot.date, "units": take, "cost_nav": lot.nav, "gain": g})
        units, gain, left = units + take, gain + g, left - g
    return {"rows": rows, "units": units, "amount": units * nav, "gain": gain, "notes": notes}


def unrealised(lots, nav, on, lt_days=365):
    on = _d(on)
    st = sum(l.units * (nav - l.nav) for l in lots if (on - l.date).days <= lt_days)
    lt = sum(l.units * (nav - l.nav) for l in lots if (on - l.date).days > lt_days)
    return st, lt


# ---------------------------------------------------------------- tracking vs the index

def tracking(nav, tri, start=None, end=None):
    """nav, tri: pd.Series indexed by date. -> {fund_ret, index_ret, td, te, days} over [start, end]
    (td = fund return - index return; te = annualised sd of daily return differences)."""
    df = pd.concat([nav.rename("f"), tri.rename("i")], axis=1).dropna().sort_index()
    if start is not None:
        df = df[df.index >= pd.Timestamp(start)]
    if end is not None:
        df = df[df.index <= pd.Timestamp(end)]
    if len(df) < 2:
        return None
    fr, ir = df.f.iloc[-1] / df.f.iloc[0] - 1, df.i.iloc[-1] / df.i.iloc[0] - 1
    dd = df.pct_change().dropna()
    te = float((dd.f - dd.i).std(ddof=1) * math.sqrt(250)) if len(dd) > 2 else float("nan")
    return {"fund_ret": float(fr), "index_ret": float(ir), "td": float(fr - ir), "te": te, "days": len(df),
            "start": df.index[0].date(), "end": df.index[-1].date()}


def drawdown_now(series):
    s = series.dropna()
    return float(s.iloc[-1] / s.max() - 1) if len(s) else 0.0


def big_falls(series, threshold=0.20):
    """Distinct peak-to-trough falls deeper than `threshold` (a new episode starts after a full recovery).
    -> list of (peak date, trough date, fall)."""
    s = series.dropna()
    out, peak_v, peak_d, trough_v, trough_d = [], s.iloc[0], s.index[0], s.iloc[0], s.index[0]
    for d, v in s.items():
        if v >= peak_v:
            if peak_v and trough_v / peak_v - 1 <= -threshold:
                out.append((peak_d, trough_d, trough_v / peak_v - 1))
            peak_v, peak_d, trough_v, trough_d = v, d, v, d
        elif v < trough_v:
            trough_v, trough_d = v, d
    if trough_v / peak_v - 1 <= -threshold:
        out.append((peak_d, trough_d, trough_v / peak_v - 1))
    return out


# ---------------------------------------------------------------- switching and rebalancing

def switch_cost(lots, nav, on, exit_load_rate, exit_load_days, tax, lt_left):
    """One-off cost of moving everything to another fund today: exit load + tax on the gains it realises."""
    on = _d(on)
    load = sum(l.units * nav * exit_load_rate for l in lots if exit_load_rate and (on - l.date).days <= exit_load_days)
    st, lt = unrealised(lots, nav, on, tax["lt_days"])
    t = max(0.0, st) * tax["stcg"] + max(0.0, lt - max(0.0, lt_left)) * tax["ltcg"]
    return {"exit_load": load, "tax": t, "total": load + t}


def drift(values, targets, band=0.05):
    """values {holding: rupees}, targets {holding: weight}. Only with 2+ targets. -> list of
    (holding, weight, target) outside the band; proposals redirect new SIP money first."""
    if len(targets) < 2:
        return []
    tot = sum(values.get(h, 0.0) for h in targets)
    if tot <= 0:
        return []
    return [(h, values.get(h, 0.0) / tot, w) for h, w in targets.items() if abs(values.get(h, 0.0) / tot - w) > band]
