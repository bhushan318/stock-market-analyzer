"""Audit runs -> AUDIT/results/*.csv, AUDIT/charts/*.png, AUDIT/results/summary.json.

    python -m trader audit run

Portfolios A (momentum + vetoes), B (full funnel), C (B with "never sell below buy price"),
benchmarks (Nifty 500 TRI, Nifty500 Momentum 50 TRI - expense), 1,000 random portfolios,
robustness and signal ICs. Every run starts with Rs 1 lakh on its own period.
"""

import copy
import json
import time

import numpy as np
import pandas as pd

from .. import ROOT
from . import engine, signals
from .data import decision_dates, derive, load_raw

OUT = ROOT / "AUDIT"
RES, CH = OUT / "results", OUT / "charts"
STRESS = [("2008", "2008-01-01", "2008-12-31"), ("2011", "2011-01-01", "2011-12-31"),
          ("2015-16", "2015-03-01", "2016-02-29"), ("2018 midcap fall", "2018-01-01", "2018-12-31"),
          ("Feb-Mar 2020", "2020-02-01", "2020-03-31"), ("Sep 2024-Apr 2025", "2024-09-01", "2025-04-30")]


class Ctx:
    def __init__(self, cfg, X=None):
        self.cfg, self.a = cfg, cfg["audit"]
        self.raw = load_raw(cfg) if X is None else None
        self.X = X or derive(cfg, self.raw, cfg["audit"].get("data_end"))
        X = self.X
        self.cal, self.sector = X["cal"], X["sector"]
        Cf = pd.DataFrame(X["C"]).ffill().to_numpy()
        self.S_cache, self.sw_cache = {}, {}
        self.base_D = {"cal": self.cal, "O": X["O"], "C": Cf, "M": X["M"], "DIV": X["DIV"],
                       "LOCK_UP": X["LOCK_UP"], "LOCK_DN": X["LOCK_DN"]}

    def span(self, start, end=None):
        i0 = int(self.cal.searchsorted(pd.Timestamp(start)))
        i1 = len(self.cal) if end is None else int(self.cal.searchsorted(pd.Timestamp(end) + pd.Timedelta(days=1)))
        return i0, i1

    def S(self, how="monthly", X=None):
        key = how if X is None else (how, id(X))
        if key not in self.S_cache:
            dec = decision_dates(self.cal, how)
            dec = dec[dec >= 260]  # momentum needs a year of history
            self.S_cache[key] = (dec, signals.compute(X or self.X, self.a, dec))
        return self.S_cache[key]

    def switch(self, buffer):
        if buffer not in self.sw_cache:
            self.sw_cache[buffer] = signals.market_switch(self.X["n5"], self.a["switch"]["ma"], buffer)
        return self.sw_cache[buffer]

    def run(self, mode, start, end=None, tax_on=True, over=None, how=None, use=None, rng=None, track=False, S=None):
        a = copy.deepcopy(self.a)
        for k, v in (over or {}).items():
            a[k] = v
        how = how or a["rebalance"]
        dec, S_ = S or self.S(how)
        i0, i1 = self.span(start, end)
        days = [d for d in dec if i0 <= d < i1 - 1]
        plan = signals.make_plan(S_, a, dec, self.sector, mode, use, self.switch(a["switch"]["buffer"]), rng)
        D = dict(self.base_D, EXIT_VETO=S_["exit_veto"])
        stop = None if mode == "C" else a["stop_pct"]
        r = engine.run(D, i0, i1, plan, days, a, tax_on=tax_on, stop_pct=stop, no_loss_exit=(mode == "C"),
                       log_trades=(rng is None), track=track)
        r["i0"], r["i1"], r["dates"] = i0, i1, self.cal[i0:i1]
        return r


# ---------------------------------------------------------------- metrics

def drawdown(e):
    peak = np.maximum.accumulate(e)
    return e / peak - 1


def recover_days(e, dates):
    dd = drawdown(e)
    k = int(dd.argmin())
    pk = int(np.argmax(e[:k + 1])) if k > 0 else 0
    after = np.where(e[k:] >= e[pk])[0]
    end = dates[k + after[0]] if len(after) else dates[-1]
    return (end - dates[pk]).days, bool(len(after))


def metrics(r_pre, r_post, capital, rf=0.065):
    e, dates = r_pre["equity"], r_pre["dates"]
    yrs = (dates[-1] - dates[0]).days / 365.25
    ret = np.diff(e) / e[:-1]
    rfd = (1 + rf) ** (1 / 252) - 1
    ex = ret - rfd
    vol = ret.std() * np.sqrt(252)
    down = ex[ex < 0]
    cagr = (r_pre["liq_before_tax"] / capital) ** (1 / yrs) - 1
    cagr_t = (r_post["liq_after_tax"] / capital) ** (1 / yrs) - 1
    dd = drawdown(e).min()
    rec, recovered = recover_days(e, dates)
    tr = r_pre["trades"]
    # profit concentration counts open positions at their liquidation value (CUPID, open at the end,
    # was the biggest winner and was missed when only closed trades counted - AUDIT/02 bug 6)
    pnl = np.array([t["pnl"] for t in tr] + [x[1] for x in r_pre.get("open_pnl", [])]) if (tr or r_pre.get("open_pnl")) else np.array([0.0])
    rets = np.array([t["ret"] for t in tr]) if tr else np.array([np.nan])
    wins, losses = rets[rets > 0], rets[rets <= 0]
    buys = sum(t["cost"] for t in tr) + sum(p["cost"] for p in r_pre["open"].values())
    top10 = np.sort(pnl)[::-1][:10].sum()
    big = np.abs(ret) > 0.20  # a 5-stock delivery portfolio moving >20% in a day is a data suspect
    return {"years": yrs, "suspect_days_gt20pct": int(big.sum()),
            "suspect_dates": ";".join(str(dates[k + 1].date()) for k in np.where(big)[0][:5]), "cagr_pre_tax": cagr, "cagr_after_tax": cagr_t, "max_dd": dd, "dd_recovery_days": rec,
            "dd_recovered": recovered, "volatility": vol, "sharpe": ex.mean() * 252 / (ex.std() * np.sqrt(252)),
            "sortino": ex.mean() * 252 / (np.sqrt((down ** 2).mean()) * np.sqrt(252)) if len(down) else np.nan,
            "calmar": cagr / abs(dd) if dd < 0 else np.nan, "turnover_per_yr": buys / e.mean() / yrs,
            "trades": len(tr), "trades_per_yr": len(tr) / yrs, "win_rate": float((rets > 0).mean()) if tr else np.nan,
            "avg_win": float(wins.mean()) if len(wins) else np.nan, "avg_loss": float(losses.mean()) if len(losses) else np.nan,
            "win_loss_ratio": float(wins.mean() / -losses.mean()) if len(wins) and len(losses) and losses.mean() < 0 else np.nan,
            "avg_hold_days": float(np.mean([t["days"] for t in tr])) if tr else np.nan,
            "median_hold_days": float(np.median([t["days"] for t in tr])) if tr else np.nan,
            "time_in_cash": float(np.mean(r_pre["cash_share"])), "top10_profit_share": top10 / pnl.sum() if pnl.sum() > 0 else np.nan,
            "max_position_weight": r_pre.get("max_weight", 0.0), "largest_position_at_end": r_pre.get("max_weight_end", 0.0),
            "open_positions_pnl_inr": sum(x[1] for x in r_pre.get("open_pnl", [])), "charges_inr": r_pre["charges"], "taxes_inr": r_post["tax_paid"] + r_post["final_tax"],
            "dividends_inr": r_pre["dividends"], "final_pre_tax": r_pre["liq_before_tax"], "final_after_tax": r_post["liq_after_tax"]}


def bench_run(series, start, end, capital, cal, expense=0.0, ltcg=0.125, exempt=125000):
    s = series.loc[pd.Timestamp(start):pd.Timestamp(end) if end else None].dropna()
    t = np.arange(len(s)) / 252
    e = capital * s.to_numpy() / s.iloc[0] * (1 - expense) ** t
    gain = e[-1] - capital
    after = e[-1] - ltcg * max(0.0, gain - exempt)
    r = {"equity": e, "dates": s.index, "liq_before_tax": e[-1], "liq_after_tax": after, "trades": [], "open": {},
         "cash_share": np.zeros(len(e)), "charges": 0.0, "tax_paid": 0.0, "final_tax": e[-1] - after, "dividends": 0.0}
    return r


def yearly(e, dates):
    s = pd.Series(e, index=dates)
    y = s.groupby(s.index.year).last()
    first = s.iloc[0]
    prev = pd.concat([pd.Series([first], index=[y.index[0] - 1]), y.iloc[:-1]])
    prev.index = y.index
    return y / prev.values - 1, y - prev.values


def stress(e, dates):
    s = pd.Series(e, index=dates)
    out = {}
    for name, a, b in STRESS:
        w = s.loc[a:b]
        if len(w) < 5:
            out[name] = (np.nan, np.nan)
            continue
        out[name] = (w.iloc[-1] / w.iloc[0] - 1, drawdown(w.to_numpy()).min())
    return out


# ---------------------------------------------------------------- pieces

def trades_frame(ctx, r, name):
    rows = []
    for t in r["trades"]:
        rows.append({"portfolio": name, "symbol": ctx.X["syms"][t["j"]], "sector": ctx.sector[t["j"]],
                     "entry_date": ctx.cal[t["entry_i"]].date(), "exit_date": ctx.cal[t["exit_i"]].date(),
                     "entry_price": round(t["entry_px_raw"], 2), "exit_price": round(t["exit_px_raw"], 2),
                     "shares": t["shares_raw"], "cost_inr": round(t["cost"], 2), "proceeds_inr": round(t["proceeds"], 2),
                     "charges_inr": round(t["charges"], 2), "pnl_inr": round(t["pnl"], 2), "return": round(t["ret"], 4),
                     "hold_days": t["days"], "tax_lot": t["term"], "fy": f"{t['fy']}-{(t['fy'] + 1) % 100:02d}",
                     "exit_reason": t["reason"]})
    for j, p in r["open"].items():
        rows.append({"portfolio": name, "symbol": ctx.X["syms"][j], "sector": ctx.sector[j],
                     "entry_date": ctx.cal[p["bi"]].date(), "exit_date": None, "entry_price": round(p["px_raw"], 2),
                     "shares": p["sh_raw"], "cost_inr": round(p["cost"], 2), "exit_reason": "open at end"})
    return pd.DataFrame(rows)


def signal_table(ctx, how="monthly"):
    dec, S = ctx.S(how)
    O, Cf = ctx.X["O"], ctx.base_D["C"]
    T = len(ctx.cal)
    fin = signals.final_score(S, ctx.a["evidence"]["use"])
    rows = []
    for k, i in enumerate(dec):
        short = np.where(S["rank"][k] <= ctx.a["shortlist"])[0]
        if i + 1 >= T:
            continue
        ent = np.where(np.isnan(O[i + 1, short]), Cf[i + 1, short], O[i + 1, short])
        f1 = Cf[min(i + 22, T - 1), short] / ent - 1 if i + 22 < T else np.full(len(short), np.nan)
        f3 = Cf[min(i + 64, T - 1), short] / ent - 1 if i + 64 < T else np.full(len(short), np.nan)
        for n_, j in enumerate(short):
            rows.append({"date": ctx.cal[i].date(), "symbol": ctx.X["syms"][j], "sector": ctx.sector[j],
                         "mom_z": S["mom"][k, j], "mom_rank": S["rank"][k, j],
                         **{f"sig_{s}": int(S["pts"][s][k, j]) for s in "abcde"}, "sig_d_deal_only": int(S["d_deal_only"][k, j]),
                         "final_score": fin[k, j], "veto": int(S["veto"][k, j]), "fwd_1m": f1[n_], "fwd_3m": f3[n_]})
    return pd.DataFrame(rows)


def ic_table(sig, oos_start):
    out = []
    for s in ["mom_z", "sig_b", "sig_c", "sig_d", "sig_e", "final_score"]:
        for h in ["fwd_1m", "fwd_3m"]:
            for per, g in [("in-sample", sig[sig.date < oos_start]), ("out-of-sample", sig[sig.date >= oos_start])]:
                ics = []
                for d, x in g.dropna(subset=[h]).groupby("date"):
                    if x[s].nunique() > 1 and len(x) >= 5:
                        ics.append((pd.Timestamp(d).year, x[s].rank().corr(x[h].rank())))
                if not ics:
                    out.append({"signal": s, "horizon": h, "period": per, "mean_ic": np.nan, "t_stat": np.nan, "n_dates": 0})
                    continue
                v = np.array([x[1] for x in ics])
                yrs = pd.Series([x[1] > 0 for x in ics], index=[x[0] for x in ics]).groupby(level=0).mean()
                out.append({"signal": s, "horizon": h, "period": per, "mean_ic": v.mean(),
                            "t_stat": v.mean() / v.std(ddof=1) * np.sqrt(len(v)) if len(v) > 2 else np.nan,
                            "hit_rate": (v > 0).mean(), "n_dates": len(v),
                            "hit_rate_by_year": ";".join(f"{y}:{h_:.0%}" for y, h_ in yrs.items())})
    return pd.DataFrame(out)


def c_extras(ctx, r):
    tr = pd.DataFrame(r["tracks"], columns=["i", "j", "bi", "uw"])
    if tr.empty:
        return {}
    tr["date"] = ctx.cal[tr["i"].to_numpy()]
    me = tr.groupby("i").agg(date=("date", "first"), losing=("uw", lambda x: int((x < 0).sum())))
    me = me[me.date.dt.is_month_end | (me.date.dt.month != me.date.shift(-1).dt.month)]
    longest = 0
    for (j, bi), g in tr.groupby(["j", "bi"]):
        neg = (g.uw < 0).to_numpy()
        d = g.date.to_numpy()
        run_start = None
        for k in range(len(neg)):
            if neg[k] and run_start is None:
                run_start = d[k]
            if (not neg[k] or k == len(neg) - 1) and run_start is not None:
                longest = max(longest, int((d[k] - run_start) / np.timedelta64(1, "D")))
                run_start = None
    return {"month_end_losing_positions": me[["date", "losing"]].assign(date=lambda x: x.date.dt.date),
            "longest_losing_days": longest, "worst_open_mtm": float(tr.uw.min()),
            "avg_losing_positions_month_end": float(me.losing.mean())}


def random_dist(ctx, start, end, n, seed):
    rng = np.random.default_rng(seed)
    out = []
    t0 = time.time()
    for k in range(n):
        r = ctx.run("R", start, end, tax_on=True, rng=np.random.default_rng(rng.integers(1 << 62)))
        yrs = (r["dates"][-1] - r["dates"][0]).days / 365.25
        out.append((r["liq_after_tax"] / ctx.a["capital"]) ** (1 / yrs) - 1)
        if k == 9:
            print(f"    random: {(time.time() - t0) / 10:.2f}s per run", flush=True)
    return np.array(out)


# ---------------------------------------------------------------- main

def main(cfg, args=None, ctx=None):
    RES.mkdir(parents=True, exist_ok=True)
    CH.mkdir(parents=True, exist_ok=True)
    ctx = ctx or Ctx(cfg)
    a, cap = ctx.a, ctx.a["capital"]
    job = getattr(args, "source", "all") if args else "all"
    if job in ("all", "integrity"):
        from .integrity import run_all
        print("Integrity tests ...", flush=True)
        res = run_all(cfg, ctx)
        print("  " + ", ".join(f"{k}:{'PASS' if v[0] else 'FAIL'}" for k, v in sorted(res.items())), flush=True)
        if job == "integrity":
            return ctx, None, None, None
    IS, OOS = a["in_sample"], a["out_sample"]
    periods = {"full": (IS[0], OOS[1]), "in-sample": tuple(IS), "out-of-sample": tuple(OOS)}
    summary = {"periods": {k: [str(v[0]), str(v[1] or ctx.cal[-1].date())] for k, v in periods.items()}}
    M, runs = [], {}
    print("Portfolios A, B, C ...", flush=True)
    for mode in "ABC":
        for per, (s, e) in periods.items():
            pre = ctx.run(mode, s, e, tax_on=False, track=(mode == "C"))
            post = ctx.run(mode, s, e, tax_on=True)
            runs[(mode, per)] = (pre, post)
            M.append({"portfolio": mode, "period": per, **metrics(pre, post, cap)})
            print(f"  {mode} {per}: {M[-1]['cagr_pre_tax']:+.1%} pre-tax, {M[-1]['cagr_after_tax']:+.1%} after, "
                  f"DD {M[-1]['max_dd']:.0%}, {M[-1]['trades']} trades", flush=True)
    bench = {"Nifty 500 TRI": (ctx.X["tri"]["Nifty 500 TRI"], 0.0),
             "Momentum 50 TRI - 0.5%": (ctx.X["tri"]["Nifty500 Momentum 50 TRI"], a["momentum_fund_expense"])}
    for name, (ser, exp) in bench.items():
        for per, (s, e) in periods.items():
            r = bench_run(ser, s, e, cap, ctx.cal, exp, a["tax"]["ltcg"], a["tax"]["ltcg_exempt"])
            runs[(name, per)] = (r, r)
            M.append({"portfolio": name, "period": per, **metrics(r, r, cap)})
    MT = pd.DataFrame(M)
    MT.to_csv(RES / "metrics.csv", index=False)
    pd.DataFrame(ctx.X["div_rejected"], columns=["ex_date", "symbol", "rs_per_share", "prev_close", "ex_open",
                                                 "treated_as_split"]).to_csv(RES / "dividends_rejected.csv", index=False)
    pd.DataFrame(ctx.X["veto_log"], columns=["session", "symbol", "rules", "announced", "text"]) \
        .to_csv(RES / "veto_events.csv", index=False)

    # equity curves, trades
    eqs = {}
    for (name, per), (pre, post) in runs.items():
        eqs[f"{name} | {per} | pre-tax"] = pd.Series(pre["equity"], index=pre["dates"])
        if name in "ABC":
            eqs[f"{name} | {per} | after-tax (tax paid each FY)"] = pd.Series(post["equity"], index=post["dates"])
    pd.DataFrame(eqs).to_csv(RES / "equity_daily.csv", index_label="date")
    pd.concat([trades_frame(ctx, runs[(m, p)][0], f"{m} {p}") for m in "ABC" for p in periods], ignore_index=True) \
        .to_csv(RES / "trades.csv", index=False)
    logs = [(m, p, ctx.cal[i].date(), ctx.X["syms"][j], kind, why) for m in "ABC" for p in periods
            for (i, j, kind, why) in runs[(m, p)][0]["log"]]
    pd.DataFrame(logs, columns=["portfolio", "period", "date", "symbol", "event", "detail"]).to_csv(RES / "fill_log.csv", index=False)

    # yearly, stress
    Y = []
    for (name, per), (pre, _) in runs.items():
        if per != "full":
            continue
        yr, inr = yearly(pre["equity"], pre["dates"])
        for y in yr.index:
            Y.append({"portfolio": name, "year": y, "return": yr[y], "profit_inr": inr[y]})
    YT = pd.DataFrame(Y)
    YT.to_csv(RES / "yearly.csv", index=False)
    ST = []
    for (name, per), (pre, _) in runs.items():
        if per == "full":
            for w, (ret, dd) in stress(pre["equity"], pre["dates"]).items():
                ST.append({"portfolio": name, "window": w, "return": ret, "max_dd": dd})
    pd.DataFrame(ST).to_csv(RES / "stress.csv", index=False)

    # C extras
    cx = {}
    for per in periods:
        x = c_extras(ctx, runs[("C", per)][0])
        if x:
            x.pop("month_end_losing_positions").to_csv(RES / f"C_losing_positions_month_end_{per}.csv", index=False)
            cx[per] = x
    summary["C_extras"] = cx

    # signals + IC
    print("Signal table + IC ...", flush=True)
    sig = signal_table(ctx)
    sig.to_csv(RES / "signals_shortlist.csv", index=False)
    ic = ic_table(sig, pd.Timestamp(OOS[0]).date())
    ic.to_csv(RES / "signal_ic.csv", index=False)

    # random portfolios
    n = a["random_runs"] if not (args and getattr(args, "source", "") == "quick") else 20
    print(f"Random portfolios x{n} (in- and out-of-sample) ...", flush=True)
    rnd = {}
    for per in ("in-sample", "out-of-sample"):
        s, e = periods[per]
        rnd[per] = random_dist(ctx, s, e, n, a["seed"] + (0 if per == "in-sample" else 1))
        pd.Series(rnd[per]).to_csv(RES / f"random_after_tax_cagr_{per}.csv", index=False, header=["cagr_after_tax"])
    pct = {}
    for per in rnd:
        for mode in "AB":
            v = MT[(MT.portfolio == mode) & (MT.period == per)].cagr_after_tax.iloc[0]
            pct[f"{mode} {per}"] = float((rnd[per] < v).mean())
    summary["random_percentile_after_tax"] = pct
    summary["random_median_after_tax"] = {p: float(np.median(v)) for p, v in rnd.items()}

    # robustness
    print("Robustness ...", flush=True)
    rob = robustness(ctx, periods)
    rob.to_csv(RES / "robustness.csv", index=False)
    json.dump(summary, open(RES / "summary.json", "w"), indent=1, default=str)
    charts(ctx, runs, rnd, MT, rob)
    print("Done ->", OUT, flush=True)
    return ctx, MT, rob, summary


def robustness(ctx, periods):
    a, cap = ctx.a, ctx.a["capital"]
    rows = []

    def rec(test, value, mode, over=None, how=None, use=None, per_list=("in-sample", "out-of-sample"), S=None, extra=None):
        for per in per_list:
            s, e = periods[per]
            pre = ctx.run(mode, s, e, tax_on=False, over=over, how=how, use=use, S=S)
            post = ctx.run(mode, s, e, tax_on=True, over=over, how=how, use=use, S=S)
            m = metrics(pre, post, cap)
            rows.append({"test": test, "value": value, "portfolio": mode, "period": per,
                         "cagr_pre_tax": m["cagr_pre_tax"], "cagr_after_tax": m["cagr_after_tax"], "max_dd": m["max_dd"],
                         "sharpe": m["sharpe"], "trades": m["trades"], **(extra or {})})
            if test == "base":
                ctx._base = getattr(ctx, "_base", {})
                ctx._base[(mode, per)] = (pre, post)
            print(f"  {test}={value} {mode} {per}: {m['cagr_after_tax']:+.1%} after tax", flush=True)

    for mode in "AB":
        rec("base", "-", mode)
        for v in (15, 35):
            rec("shortlist", v, mode, over={"shortlist": v})
        for v in (30, 50):
            rec("hold_rank", v, mode, over={"hold_rank": v})
        for v in (0.10, 0.20):
            rec("stop_pct", v, mode, over={"stop_pct": v})
        rec("rebalance", "weekly", mode, how="weekly")
        for v in (0.0, 0.04):
            rec("switch_buffer", v, mode, over={"switch": {"ma": a["switch"]["ma"], "buffer": v}})
        rec("costs", "x2", mode, over={"cost_mult": 2.0})
        rec("slippage", "x2", mode, over={"slippage": a["slippage"] * 2})
        rec("delay", "+1 day", mode, over={"delay_days": 1})
    for sgl in a["evidence"]["use"]:
        rec("ablation B without", sgl, "B", use=[x for x in a["evidence"]["use"] if x != sgl])
    # all event / fundamental inputs one session later (is same-day data needed?)
    dec, _ = ctx.S()
    Xs = signals.shift_events(ctx.X)
    rec("evidence lagged", "+1 session", "B", S=(dec, signals.compute(Xs, a, dec)))
    # start-date sensitivity: full period from 12 consecutive month starts
    st = pd.Timestamp(a["in_sample"][0])
    for k in range(12):
        s = (st + pd.DateOffset(months=k)).date().isoformat()
        for mode in "AB":
            pre = ctx.run(mode, s, None, tax_on=False)
            post = ctx.run(mode, s, None, tax_on=True)
            m = metrics(pre, post, cap)
            rows.append({"test": "start_date", "value": s, "portfolio": mode, "period": "start->end",
                         "cagr_pre_tax": m["cagr_pre_tax"], "cagr_after_tax": m["cagr_after_tax"], "max_dd": m["max_dd"],
                         "sharpe": m["sharpe"], "trades": m["trades"]})
    # without the 5 best trades (profit removed, no re-compounding: an approximation)
    for mode in "AB":
        for per in ("in-sample", "out-of-sample"):
            pre, post = ctx._base[(mode, per)]
            best = sorted([t["pnl"] for t in pre["trades"]] + [x[1] for x in pre["open_pnl"]], reverse=True)[:5]
            yrs = (pre["dates"][-1] - pre["dates"][0]).days / 365.25
            adj_pre = pre["liq_before_tax"] - sum(best)
            adj_post = post["liq_after_tax"] - sum(best) * (1 - a["tax"]["stcg"])
            rows.append({"test": "without top 5 trades", "value": f"-Rs {sum(best):,.0f}", "portfolio": mode, "period": per,
                         "cagr_pre_tax": (max(adj_pre, 1) / cap) ** (1 / yrs) - 1,
                         "cagr_after_tax": (max(adj_post, 1) / cap) ** (1 / yrs) - 1})
    return pd.DataFrame(rows)


def charts(ctx, runs, rnd, MT, rob):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    for per in ("full", "in-sample", "out-of-sample"):
        fig, ax = plt.subplots(2, 1, figsize=(11, 8), sharex=True, gridspec_kw={"height_ratios": [3, 1.3]})
        for name in ["A", "B", "C", "Nifty 500 TRI", "Momentum 50 TRI - 0.5%"]:
            pre = runs[(name, per)][0]
            lab = {"A": "A momentum", "B": "B full funnel", "C": "C never sell at a loss"}.get(name, name)
            ax[0].plot(pre["dates"], pre["equity"], label=lab, lw=1.2)
            ax[1].plot(pre["dates"], drawdown(pre["equity"]) * 100, lw=0.9)
        ax[0].set_yscale("log")
        ax[0].set_ylabel("Rs (log), before tax")
        ax[0].legend(fontsize=8)
        ax[0].set_title(f"Equity, {per} (each starts at Rs 1 lakh)")
        ax[1].set_ylabel("drawdown %")
        fig.tight_layout()
        fig.savefig(CH / f"equity_{per}.png", dpi=110)
        plt.close(fig)
    for per, v in rnd.items():
        fig, ax = plt.subplots(figsize=(9, 4.5))
        ax.hist(v * 100, bins=40, color="#999")
        for mode, col in (("A", "tab:blue"), ("B", "tab:red")):
            x = MT[(MT.portfolio == mode) & (MT.period == per)].cagr_after_tax.iloc[0] * 100
            ax.axvline(x, color=col, lw=2, label=f"{mode}: {x:.1f}%")
        ax.set_xlabel("CAGR after tax, %")
        ax.set_title(f"{len(v)} random portfolios, {per}")
        ax.legend()
        fig.tight_layout()
        fig.savefig(CH / f"random_{per}.png", dpi=110)
        plt.close(fig)
    nb = rob[rob.test.isin(["base", "shortlist", "hold_rank", "stop_pct", "rebalance", "switch_buffer", "costs", "slippage", "delay"])]
    for mode in "AB":
        t = nb[nb.portfolio == mode].assign(lab=lambda x: x.test + "=" + x.value.astype(str))
        piv = t.pivot_table(index="lab", columns="period", values="cagr_after_tax")
        fig, ax = plt.subplots(figsize=(7, 0.35 * len(piv) + 1.5))
        im = ax.imshow(piv.to_numpy() * 100, cmap="RdYlGn", aspect="auto")
        ax.set_yticks(range(len(piv)), piv.index, fontsize=8)
        ax.set_xticks(range(len(piv.columns)), piv.columns)
        for (y, x), v in np.ndenumerate(piv.to_numpy() * 100):
            ax.text(x, y, f"{v:.1f}", ha="center", va="center", fontsize=8)
        fig.colorbar(im, ax=ax, label="CAGR after tax %")
        ax.set_title(f"Parameter neighbourhood, portfolio {mode}")
        fig.tight_layout()
        fig.savefig(CH / f"neighbourhood_{mode}.png", dpi=110)
        plt.close(fig)
