"""Stage 1-3 signals on decision days (no look-ahead: every rolling window ends at the decision row,
event tables are already shifted to the session they became public - see data.py).

Stage 1  mom_z = mean of cross-sectional z-scores (over the universe) of
         (12-1 month return / annualised daily vol) and (6-1 month return / annualised daily vol).
         Eligible: in universe, close > 200-day average, close >= (1 - near_high) x 52-week high.
         Rank among eligible by mom_z; shortlist = top `shortlist`; hold while rank <= hold_rank.
Stage 2  points (fixed weights, one each): a results (EXCLUDED - no history), b delivery,
         c F&O long build-up, d promoter buy / bulk-block buy deal, e sector relative strength.
Stage 3  veto: any veto announcement in the last `veto.days` calendar days, or F&O ban today.
"""

import numpy as np
import pandas as pd


def market_switch(n5, ma=200, buffer=0.02):
    """Daily on/off with hysteresis: off below MA x (1-b), back on above MA x (1+b)."""
    sma = n5.rolling(ma, min_periods=int(ma * 0.75)).mean()
    on, out = True, []
    for c, s in zip(n5.to_numpy(), sma.to_numpy()):
        if not (np.isnan(c) or np.isnan(s)):
            if on and c < s * (1 - buffer):
                on = False
            elif not on and c > s * (1 + buffer):
                on = True
        out.append(on)
    return np.array(out)


def _window_any(E, cal, days, idx):
    """For rows idx: did any event occur in the last `days` calendar days (inclusive of today)?"""
    cs = np.vstack([np.zeros((1, E.shape[1]), int), np.cumsum(E, axis=0)])
    start = np.searchsorted(cal.values, (cal[idx] - pd.Timedelta(days=days - 1)).values, side="left")
    return (cs[idx + 1] - cs[start]) > 0


def industry_index(C, universe, sector):
    """Equal-weight daily index per industry label from universe members (returns clipped +-20%)."""
    r = (C / C.shift(1) - 1).where(universe).clip(-0.2, 0.2)
    out = {}
    for lab in sorted({s for s in sector if s}):
        cols = C.columns[sector == lab]
        rr = r[cols].mean(axis=1).fillna(0.0)
        out[lab] = (1 + rr).cumprod()
    return pd.DataFrame(out, index=C.index)


def compute(X, a, dec_idx):
    """-> dict of (len(dec_idx) x N) arrays + a few daily arrays."""
    m, ev = a["momentum"], a["evidence"]
    C, cal, uni = X["Cdf"], X["cal"], X["universe"]
    Cc = C.ffill(limit=5)
    lr = np.log(Cc / Cc.shift(1))
    vol = lr.rolling(m["vol_window"], min_periods=int(m["vol_window"] * 0.8)).std() * np.sqrt(252)
    r12 = Cc.shift(m["skip"]) / Cc.shift(m["long"]) - 1
    r6 = Cc.shift(m["skip"]) / Cc.shift(m["mid"]) - 1
    sma = Cc.rolling(m["trend_ma"], min_periods=int(m["trend_ma"] * 0.9)).mean()
    hi = Cc.rolling(m["high_window"], min_periods=int(m["high_window"] * 0.95)).max()
    rows = cal[dec_idx]
    s1, s2 = (r12 / vol).loc[rows], (r6 / vol).loc[rows]
    base = uni.loc[rows] & s1.notna() & s2.notna()

    def z(s):
        s = s.where(base)
        return s.sub(s.mean(axis=1), axis=0).div(s.std(axis=1), axis=0)

    mom = (z(s1) + z(s2)) / 2
    elig = base & (Cc.loc[rows] > sma.loc[rows]) & (Cc.loc[rows] >= (1 - m["near_high"]) * hi.loc[rows])
    momE = mom.where(elig)
    rank = momE.rank(axis=1, ascending=False, method="first")

    # stage 2
    D = X["DELIV"]
    b = (D.rolling(ev["deliv_short"], min_periods=int(ev["deliv_short"] * 0.75)).mean()
         > D.rolling(ev["deliv_long"], min_periods=int(ev["deliv_long"] * 0.75)).mean()).loc[rows]
    w = ev["oi_window"]
    FOI = X["FOI"]
    c = (X["is_fno"] & (Cc / Cc.shift(w) - 1 > 0) & (FOI - FOI.shift(w) > 0)).loc[rows]
    d = _window_any(X["DEAL"] | X["PROM"], cal, ev["deal_days"], dec_idx)
    d_deal = _window_any(X["DEAL"], cal, ev["deal_days"], dec_idx)
    sec = np.asarray(X["sector"], dtype=object)
    I = industry_index(C, uni, sec)
    ret_s = Cc / Cc.shift(ev["sector_days"]) - 1
    lab_cols = {lab: I[lab] for lab in I.columns}
    e = np.zeros((len(rows), C.shape[1]), bool)
    for lab, s in lab_cols.items():
        cols = np.where(sec == lab)[0]
        ir = (s / s.shift(ev["sector_days"]) - 1).loc[rows].to_numpy()
        up = (s > s.rolling(ev["sector_ma"], min_periods=int(ev["sector_ma"] * 0.9)).mean()).loc[rows].to_numpy()
        e[:, cols] = (ret_s.iloc[:, cols].loc[rows].to_numpy() > ir[:, None]) & up[:, None]
    pts = {"a": np.zeros(e.shape, bool), "b": b.to_numpy(), "c": c.to_numpy(), "d": d, "e": e}
    veto = _window_any(X["VETO"], cal, a["veto"]["days"], dec_idx) | X["BAN"][dec_idx]
    exit_veto = X["VETO"] | (X["BAN"] if a["veto"]["exit_on_ban"] else False)
    return {"rows": rows, "mom": mom.to_numpy(), "elig": elig.to_numpy(), "rank": rank.to_numpy(), "pts": pts,
            "d_deal_only": d_deal, "veto": veto, "exit_veto": exit_veto}


def shift_events(X):
    """Copy of X with deals, promoter/veto announcements, F&O ban, delivery % and F&O OI one session later."""
    Xs = dict(X)
    for key in ("DEAL", "PROM", "VETO", "BAN"):
        Xs[key] = np.vstack([np.zeros((1, X[key].shape[1]), bool), X[key][:-1]])
    Xs["DELIV"] = X["DELIV"].shift(1)
    Xs["FOI"] = X["FOI"].shift(1)
    Xs["is_fno"] = X["is_fno"].shift(1, fill_value=False)
    return Xs


def final_score(S, use):
    sc = S["mom"].copy()
    for k in use:
        sc = sc + S["pts"][k].astype(float)
    return sc


def make_plan(S, a, dec_idx, sector, mode="B", use=None, switch=None, rng=None, buy_ok=None, score=None):
    """mode A: momentum order; B/C: final score order; R: random order of eligible stocks.
    buy_ok: optional (len(dec_idx) x N) bool, extra buy filter (round 2: sector trend, fundamentals).
    score: optional (len(dec_idx) x N) order of the shortlist instead of the momentum score (round 3, Q10 ML);
           the shortlist itself, the hold/exit rank, vetoes and the sector cap still use the momentum rank.
    Returns plan(i, held) for engine.run."""
    pos_of = {d: k for k, d in enumerate(dec_idx)}
    use = a["evidence"]["use"] if use is None else use
    if score is None:
        score = S["mom"] if mode == "A" else final_score(S, use)
    n_short, hold, cap = a["shortlist"], a["hold_rank"], a["max_per_sector"]

    def plan(i, held):
        k = pos_of[i]
        rk, veto = S["rank"][k], S["veto"][k]
        sells = set() if a.get("no_rank_exit") else {j for j in held if not (rk[j] <= hold)}
        if switch is not None and not switch[i]:
            return sells, []
        if mode == "R":
            pool = np.where(S["elig"][k] & ~veto)[0]
            order = rng.permutation(pool)
        else:
            short = np.where(rk <= n_short)[0]
            short = short[~veto[short]]
            sc = np.nan_to_num(score[k][short], nan=-np.inf)
            order = short[np.argsort(-sc, kind="stable")]
        if buy_ok is not None:
            order = order[buy_ok[k][order]]
        cnt = {}
        for j in held:
            if j not in sells and sector[j]:
                cnt[sector[j]] = cnt.get(sector[j], 0) + 1
        out = []
        for j in order:
            if j in held:
                continue
            s = sector[j]
            if s and cnt.get(s, 0) >= cap:
                continue
            out.append(j)
            if s:
                cnt[s] = cnt.get(s, 0) + 1
            if len(out) >= a["slots"]:
                break
        return sells, out
    return plan
