"""Audit round 2 (AUDIT/round2/): pre-registered variants of portfolio A, each in three fixed periods
P1 2006-04 -> 2012-12, P2 2013-01 -> 2019-12, P3 2020-01 -> latest, plus the full period.

    python -m trader audit r2 [q1|q2|...|q8|q9|final|all]

Every run starts with Rs 1 lakh (or the stated capital) on its own period; all returns after charges.
Rules of the round (from the brief): only the listed variants; a variant is "better" only if it beats its
question's baseline after tax in all of P1, P2, P3; "best position count" = highest minimum after-tax CAGR
over P1-P3. Choices made by those rules are written to results/choices.json and used by later questions.
"""

import copy
import json
import time

import numpy as np
import pandas as pd

from .. import ROOT
from . import engine, signals
from .data import derive
from .run import Ctx, drawdown, metrics, stress, yearly

OUT = ROOT / "AUDIT" / "round2"
RES, CH = OUT / "results", OUT / "charts"
PERIODS = {"P1": ("2006-04-01", "2012-12-31"), "P2": ("2013-01-01", "2019-12-31"), "P3": ("2020-01-01", None),
           "full": ("2006-04-01", None)}
P3_ = ("P1", "P2", "P3")
N500_FUND_EXPENSE = 0.002   # assumption: Nifty 500 index fund, direct plan
N_RANDOM = 1000


def cfg_n(n):
    return {"slots": n, "shortlist": max(25, 2 * n), "hold_rank": 40 if n <= 10 else 60}


def cagr(v, cap, dates):
    yrs = (dates[-1] - dates[0]).days / 365.25
    return (max(v, 1.0) / cap) ** (1 / yrs) - 1


class R2:
    """Thin wrapper over Ctx with the round-2 options (buy filter, extra exit arrays, switch on/off)."""

    def __init__(self, ctx):
        self.ctx, self.a, self.cap = ctx, ctx.a, ctx.a["capital"]

    def run(self, start, end, over=None, mode="A", tax_on=True, rng=None, buy_ok=None, D_extra=None,
            switch=True, log=True, score=None, track=False):
        ctx = self.ctx
        a = copy.deepcopy(ctx.a)
        for k, v in (over or {}).items():
            a[k] = v
        dec, S = ctx.S("monthly")
        i0, i1 = ctx.span(start, end)
        days = [d for d in dec if i0 <= d < i1 - 1]
        sw = ctx.switch(a["switch"]["buffer"]) if switch else None
        plan = signals.make_plan(S, a, dec, ctx.sector, mode, None, sw, rng, buy_ok, score)
        D = dict(ctx.base_D, EXIT_VETO=S["exit_veto"])
        D.update(D_extra or {})
        r = engine.run(D, i0, i1, plan, days, a, tax_on=tax_on, stop_pct=a.get("stop_pct"), log_trades=log, track=track)
        r["i0"], r["i1"], r["dates"], r["cap"] = i0, i1, ctx.cal[i0:i1], a["capital"]
        return r


def conc(r, stcg=0.20):
    """Concentration from one after-tax run: top-10 share of total profit (open positions at liquidation
    value) and CAGR with the 5 most profitable positions' profit removed (no re-compounding; removed
    profit net of 20% tax - same approximation as round 1)."""
    pnl = np.array([t["pnl"] for t in r["trades"]] + [x[1] for x in r["open_pnl"]] or [0.0])
    tot = pnl.sum()
    best = np.sort(pnl)[::-1]
    top10 = best[:10].sum() / tot if tot > 0 else np.nan
    adj = r["liq_after_tax"] - best[:5].clip(min=0).sum() * (1 - stcg)
    return {"top10_profit_share": top10, "cagr_wo_top5_after_tax": cagr(adj, r["cap"], r["dates"]),
            "top5_profit_inr": float(best[:5].clip(min=0).sum())}


def evaluate(r2, per, **spec):
    s, e = PERIODS[per]
    pre = r2.run(s, e, tax_on=False, **spec)
    post = r2.run(s, e, tax_on=True, **spec)
    m = metrics(pre, post, pre["cap"])
    yr, _ = yearly(pre["equity"], pre["dates"])
    row = {"period": per, "cagr_pre_tax": m["cagr_pre_tax"], "cagr_after_tax": m["cagr_after_tax"], "max_dd": m["max_dd"],
           "sharpe": m["sharpe"], "worst_year": float(yr.min()), "worst_year_which": int(yr.idxmin()),
           "charges_inr": m["charges_inr"], "taxes_inr": m["taxes_inr"], "trades": m["trades"],
           "time_in_cash": m["time_in_cash"], "suspect_days_gt20pct": m["suspect_days_gt20pct"],
           "max_position_weight": m["max_position_weight"], "n_trims": post.get("n_trims", 0), **conc(post)}
    return row, pre, post


def table(r2, label, question, periods=PERIODS, **spec):
    rows, runs = [], {}
    for per in periods:
        row, pre, post = evaluate(r2, per, **spec)
        rows.append({"question": question, "variant": label, **row})
        runs[per] = (pre, post)
    s = " ".join(f"{r['period']} {r['cagr_after_tax']:+.1%}/{r['max_dd']:.0%}" for r in rows)
    print(f"  {question} {label}: {s}", flush=True)
    return rows, runs


def start_spread(r2, per, **spec):
    s, e = PERIODS[per]
    st = pd.Timestamp(s)
    v = []
    for k in range(12):
        r = r2.run((st + pd.DateOffset(months=k)).date().isoformat(), e, tax_on=True, log=False, **spec)
        v.append(cagr(r["liq_after_tax"], r["cap"], r["dates"]))
    return {"start_best": max(v), "start_worst": min(v), "start_spread": max(v) - min(v)}


def random_runs(r2, per, n, seed, log=False, **spec):
    s, e = PERIODS[per]
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        r = r2.run(s, e, tax_on=True, mode="R", rng=np.random.default_rng(rng.integers(1 << 62)), log=log, **spec)
        row = {"cagr_after_tax": cagr(r["liq_after_tax"], r["cap"], r["dates"])}
        if log:
            row.update(conc(r))
        out.append(row)
    return pd.DataFrame(out)


def beats_all(rows, base_rows):
    b = {r["period"]: r["cagr_after_tax"] for r in base_rows}
    v = {r["period"]: r["cagr_after_tax"] for r in rows}
    return all(v[p] > b[p] for p in P3_)


# ---------------------------------------------------------------- arrays for exits / filters

def atr(X, n=20):
    H, L, C = (pd.DataFrame(X[k]) for k in ("H", "L", "C"))
    Cp = C.ffill().shift(1)
    tr = pd.concat([H - L, (H - Cp).abs(), (L - Cp).abs()]).groupby(level=0).max()
    return tr.rolling(n, min_periods=int(n * 0.75)).mean().to_numpy()


def weekly_below_ma(X, ma=100):
    C = X["Cdf"].ffill(limit=5)
    sma = C.rolling(ma, min_periods=int(ma * 0.9)).mean()
    cal = X["cal"]
    wk = cal.isocalendar().week.to_numpy() + 100 * cal.isocalendar().year.to_numpy()
    week_end = np.r_[wk[1:] != wk[:-1], True]
    return week_end[:, None] & (C < sma).fillna(False).to_numpy() & ~np.isnan(X["C"])


def sector_ok(ctx, ma=50):
    """Buy filter: the stock's (today's-label) equal-weight industry index is above its 50-day average on the
    decision day. Stocks without a label are not filtered (no sector index exists for them)."""
    X = ctx.X
    dec, _ = ctx.S("monthly")
    rows = ctx.cal[dec]
    sec = np.asarray(X["sector"], dtype=object)
    I = signals.industry_index(X["Cdf"], X["universe"], sec)
    up = (I > I.rolling(ma, min_periods=int(ma * 0.9)).mean()).loc[rows]
    ok = np.ones((len(dec), len(sec)), bool)
    for lab in up.columns:
        ok[:, sec == lab] = up[lab].to_numpy()[:, None]
    return ok, float(np.mean([bool(s) for s in sec]))


def turnover_rank(X, window=126):
    med = X["TO"].fillna(0).rolling(window, min_periods=window // 2).median().where(X["Cdf"].notna())
    return med.rank(axis=1, ascending=False, method="first").to_numpy()


def switch_changes(sw, i0, i1):
    s = sw[i0:i1].astype(int)
    d = np.diff(s)
    return int((d == -1).sum()), int((d == 1).sum())


# ---------------------------------------------------------------- questions

class Study:
    def __init__(self, cfg):
        RES.mkdir(parents=True, exist_ok=True)
        CH.mkdir(parents=True, exist_ok=True)
        self.cfg = cfg
        self.ctx = Ctx(cfg)
        self.r2 = R2(self.ctx)
        self.cap = self.ctx.a["capital"]
        p = RES / "choices.json"
        self.choices = json.load(open(p)) if p.exists() else {}

    def save_choice(self, k, v):
        self.choices[k] = v
        json.dump(self.choices, open(RES / "choices.json", "w"), indent=1, default=str)

    def best_n(self):
        return self.choices.get("best_n", 5)

    # Q1 ---------------------------------------------------------------
    def q1(self):
        print("Q1 concentration ...", flush=True)
        rows = []
        for per in PERIODS:
            s, e = PERIODS[per]
            post = self.r2.run(s, e, tax_on=True)
            rows.append({"portfolio": "A (5 stocks)", "period": per,
                         "cagr_after_tax": cagr(post["liq_after_tax"], self.cap, post["dates"]), **conc(post)})
            t0 = time.time()
            R = random_runs(self.r2, per, N_RANDOM, 4200 + list(PERIODS).index(per), log=True)
            R.to_csv(RES / f"q1_random_{per}.csv", index=False)
            rows.append({"portfolio": f"random median of {N_RANDOM}", "period": per,
                         **{k: float(R[k].median()) for k in R.columns}})
            rows.append({"portfolio": "Nifty500 Momentum 50 TRI", "period": per,
                         "note": "not computed: historical constituents and weights are not freely published"})
            print(f"  {per}: A {rows[-3]['cagr_after_tax']:+.1%} -> {rows[-3]['cagr_wo_top5_after_tax']:+.1%} | "
                  f"random median {rows[-2]['cagr_after_tax']:+.1%} -> {rows[-2]['cagr_wo_top5_after_tax']:+.1%} "
                  f"({time.time() - t0:.0f}s)", flush=True)
        pd.DataFrame(rows).to_csv(RES / "q1_concentration.csv", index=False)

    # Q2 ---------------------------------------------------------------
    def q2(self):
        print("Q2 position count ...", flush=True)
        rows = []
        for n in (5, 8, 10, 15, 20):
            over = cfg_n(n)
            rr, _ = table(self.r2, f"{n} positions", "Q2", over=over)
            dp = self.ctx.a["dp_charge"]
            for r in rr:
                r.update(start_spread(self.r2, r["period"], over=over))
                r["position_inr_at_start"] = self.cap / n
                r["fixed_charge_pct_round_trip"] = dp / (self.cap / n)
                r["flag_fixed_over_0.3pct"] = dp / (self.cap / n) > 0.003
            rows += rr
        T = pd.DataFrame(rows)
        T.to_csv(RES / "q2_positions.csv", index=False)
        mins = T[T.period.isin(P3_)].groupby("variant").cagr_after_tax.min()
        best = mins.idxmax()
        self.save_choice("best_n", int(best.split()[0]))
        self.save_choice("q2_min_cagr_by_n", mins.to_dict())
        print(f"  best position count (highest minimum over P1-P3): {best} ({mins.max():+.1%})", flush=True)

    # Q3 ---------------------------------------------------------------
    def q3(self):
        print("Q3 weight cap ...", flush=True)
        rows = []
        for n in (5, 10):
            base, _ = table(self.r2, f"{n} positions, no cap", "Q3", over=cfg_n(n))
            cap_, runs = table(self.r2, f"{n} positions, trim > 30%", "Q3", over={**cfg_n(n), "trim_cap": 0.30})
            for b, c in zip(base, cap_):
                post = runs[c["period"]][1]
                tr = [t for t in post["trades"] if t["reason"] == "trim"]
                c["trim_trades"] = len(tr)
                c["trim_realised_gain_inr"] = float(sum(t["pnl"] for t in tr))
                c["extra_tax_inr_vs_no_cap"] = c["taxes_inr"] - b["taxes_inr"]
            better = beats_all(cap_, base)
            for r in cap_:
                r["beats_no_cap_all_periods"] = better
            rows += base + cap_
            self.save_choice(f"trim_better_{n}", better)
        pd.DataFrame(rows).to_csv(RES / "q3_weight_cap.csv", index=False)

    # Q4 ---------------------------------------------------------------
    def q4(self):
        print("Q4 universe ...", flush=True)
        rows = []
        base, runs = table(self.r2, "top 500 (current)", "Q4")
        # share of profit from stocks outside the top 200 by turnover on the buy (signal) date
        rk = turnover_rank(self.ctx.X)
        for r in base:
            post = runs[r["period"]][1]
            items = [(t["entry_i"], t["j"], t["pnl"]) for t in post["trades"]] + \
                    [(post["open"][j]["bi"], j, p) for j, p in post["open_pnl"]]
            tot = sum(x[2] for x in items)
            out = [x for x in items if rk[x[0] - 1, x[1]] > 200]
            r["profit_outside_top200_inr"] = float(sum(x[2] for x in out))
            r["profit_share_outside_top200"] = float(sum(x[2] for x in out) / tot) if tot > 0 else np.nan
            r["positions_outside_top200"] = f"{len(out)}/{len(items)}"
            fin = post["liq_after_tax"]
            r["final_value_inr"] = fin
        rows += base
        self.ctx_u = {500: self.ctx}
        for top in (300, 200):
            cfg = copy.deepcopy(self.cfg)
            cfg["audit"]["universe"]["top"] = top
            X = derive(cfg, self.ctx.raw, cfg["audit"].get("data_end"))
            cu = Ctx(cfg, X=X)
            self.ctx_u[top] = cu
            rr, _ = table(R2(cu), f"top {top}", "Q4")
            rows += rr
            self.save_choice(f"universe_{top}_better", beats_all(rr, base))
        pd.DataFrame(rows).to_csv(RES / "q4_universe.csv", index=False)

    # Q5 ---------------------------------------------------------------
    def exit_specs(self, n):
        X = self.ctx.X
        if not hasattr(self, "_atr"):
            self._atr = atr(X)
            self._wk = weekly_below_ma(X)
        o = cfg_n(n)
        return {"i base (rank 40/60 + -15% stop)": {"over": o},
                "ii rank exit only, no stop": {"over": {**o, "stop_pct": None}},
                "iii rank exit + 2.5 x ATR(20) stop": {"over": {**o, "stop_pct": None, "atr_mult": 2.5},
                                                       "D_extra": {"ATR": self._atr}},
                "iv rank exit + weekly close < 100-day avg": {"over": {**o, "stop_pct": None},
                                                              "D_extra": {"EXIT_X": self._wk}}}

    def q5(self):
        n = self.best_n()
        print(f"Q5 exits ({n} positions) ...", flush=True)
        rows, base = [], None
        for k, (lab, spec) in enumerate(self.exit_specs(n).items()):
            rr, _ = table(self.r2, lab, "Q5", **spec)
            for r in rr:
                t0 = time.time()
                R = random_runs(self.r2, r["period"], N_RANDOM, 5000 + 10 * k + list(PERIODS).index(r["period"]), **spec)
                r["random_median_cagr_after_tax"] = float(R.cagr_after_tax.median())
                r["random_p90_cagr_after_tax"] = float(R.cagr_after_tax.quantile(0.9))
                r["A_minus_random_median"] = r["cagr_after_tax"] - r["random_median_cagr_after_tax"]
                print(f"    random {r['period']}: median {r['random_median_cagr_after_tax']:+.1%} ({time.time() - t0:.0f}s)", flush=True)
            if base is None:
                base = rr
            else:
                self.save_choice(f"exit_better::{lab}", beats_all(rr, base))
            rows += rr
            pd.DataFrame(rows).to_csv(RES / "q5_exits.csv", index=False)

    # Q6 ---------------------------------------------------------------
    def q6(self):
        print("Q6 sector filter ...", flush=True)
        ok, labelled = sector_ok(self.ctx)
        base, _ = table(self.r2, "base A", "Q6")
        rr, runs = table(self.r2, "sector index > 50-day avg (today's labels)", "Q6", buy_ok=ok)
        for r in rr:
            r["share_of_symbols_with_label"] = labelled
        better = beats_all(rr, base)
        self.save_choice("sector_filter_better", better)
        na = [{"question": "Q6", "variant": "sector filter, point-in-time labels", "period": p,
               "note": "not run: no free historical industry classification for NSE stocks"} for p in PERIODS]
        pd.DataFrame(base + rr + na).to_csv(RES / "q6_sector.csv", index=False)

    # Q7 ---------------------------------------------------------------
    def q7(self):
        n = self.best_n()
        print(f"Q7 market switch ({n} positions) ...", flush=True)
        o = cfg_n(n)
        rows, base = [], None
        specs = [("switch on, buffer 2% (base)", {"over": o}),
                 ("no switch", {"over": o, "switch": False}),
                 ("switch on, buffer 0%", {"over": {**o, "switch": {"ma": 200, "buffer": 0.0}}}),
                 ("switch on, buffer 4%", {"over": {**o, "switch": {"ma": 200, "buffer": 0.04}}})]
        for lab, spec in specs:
            rr, _ = table(self.r2, lab, "Q7", **spec)
            for r in rr:
                if spec.get("switch", True):
                    b = spec["over"].get("switch", self.ctx.a["switch"])["buffer"]
                    i0, i1 = self.ctx.span(*PERIODS[r["period"]])
                    r["switch_off_events"], r["switch_on_events"] = switch_changes(self.ctx.switch(b), i0, i1)
                    r["share_of_days_off"] = float(1 - self.ctx.switch(b)[i0:i1].mean())
                else:
                    r["switch_off_events"] = r["switch_on_events"] = 0
                    r["share_of_days_off"] = 0.0
            if base is None:
                base = rr
            else:
                self.save_choice(f"switch_better::{lab}", beats_all(rr, base))
            rows += rr
        pd.DataFrame(rows).to_csv(RES / "q7_switch.csv", index=False)

    # Q8 ---------------------------------------------------------------
    def fund(self, name, start, end, amount, expense, dates, exempt):
        ser = self.ctx.X["tri"][name].reindex(dates).ffill().bfill()
        t = np.arange(len(ser)) / 252
        v = amount * ser.to_numpy() / ser.iloc[0] * (1 - expense) ** t
        tx = self.ctx.a["tax"]["ltcg"] * max(0.0, v[-1] - amount - exempt)
        return v, v[-1] - tx

    def q8(self, spec=None, label=None):
        n = self.best_n()
        spec = spec or {"over": cfg_n(n)}
        label = label or f"DIY best ({n} positions)"
        print(f"Q8 hybrid ({label}) ...", flush=True)
        ex = self.ctx.a["tax"]["ltcg_exempt"]
        rows = []
        mom, n500 = "Nifty500 Momentum 50 TRI", "Nifty 500 TRI"
        for per, (s, e) in PERIODS.items():
            diy = {}
            for amt in (100000, 50000, 25000):
                over = {**spec.get("over", {}), "capital": amt}
                pre = self.r2.run(s, e, tax_on=False, **{**spec, "over": over})
                post = self.r2.run(s, e, tax_on=True, **{**spec, "over": over})
                diy[amt] = (pre, post)
            dates = diy[100000][0]["dates"]
            mixes = {"a 100% Momentum 50 fund": [(mom, 1.0)], f"b 100% {label}": [("DIY", 1.0)],
                     "c 50% Momentum 50 fund + 50% DIY": [(mom, 0.5), ("DIY", 0.5)],
                     "d 75% Nifty 500 index fund + 25% DIY": [(n500, 0.75), ("DIY", 0.25)]}
            for lab, parts in mixes.items():
                val, after = np.zeros(len(dates)), 0.0
                alone = len(parts) == 1
                for nm, w in parts:
                    amt = self.cap * w
                    if nm == "DIY":
                        pre, post = diy[int(amt)]
                        val += pre["equity"]
                        after += post["liq_after_tax"]
                    else:
                        exp = self.ctx.a["momentum_fund_expense"] if nm == mom else N500_FUND_EXPENSE
                        v, aft = self.fund(nm, s, e, amt, exp, dates, ex if alone else 0.0)
                        val += v
                        after += aft
                yr, _ = yearly(val, dates)
                rows.append({"question": "Q8", "variant": lab, "period": per,
                             "cagr_pre_tax": cagr(val[-1], self.cap, dates), "cagr_after_tax": cagr(after, self.cap, dates),
                             "max_dd": float(drawdown(val).min()), "worst_year": float(yr.min()), "final_after_tax_inr": after})
            print("  " + per + ": " + ", ".join(f"{r['variant'][:2]}{r['cagr_after_tax']:+.1%}/{r['max_dd']:.0%}"
                                                for r in rows[-4:]), flush=True)
        return rows

    def q8_save(self):
        pd.DataFrame(self.q8()).to_csv(RES / "q8_hybrid.csv", index=False)

    # Q9 ---------------------------------------------------------------
    def q9(self):
        from .fundamentals_filters import run_q9
        run_q9(self)

    # final -------------------------------------------------------------
    def final_spec(self):
        c = self.choices
        n = self.best_n()
        o = cfg_n(n)
        spec, parts = {"over": dict(o)}, [f"{n} positions"]
        if c.get(f"trim_better_{n}") or (n not in (5, 10) and c.get("trim_better_10")):
            spec["over"]["trim_cap"] = 0.30
            parts.append("trim > 30%")
        ex = {k.split("::")[1]: v for k, v in c.items() if k.startswith("exit_better::")}
        best_exit = [k for k, v in ex.items() if v]
        if best_exit:
            T = pd.read_csv(RES / "q5_exits.csv")
            lab = max(best_exit, key=lambda k: T[(T.variant == k) & T.period.isin(P3_)].cagr_after_tax.min())
            es = self.exit_specs(n)[lab]
            spec["over"].update(es["over"])
            if "D_extra" in es:
                spec["D_extra"] = es["D_extra"]
            parts.append(lab)
        if c.get("sector_filter_better"):
            spec["buy_ok"] = sector_ok(self.ctx)[0]
            parts.append("sector filter")
        sw = [k for k, v in c.items() if k.startswith("switch_better::") and v]
        if sw:
            T = pd.read_csv(RES / "q7_switch.csv")
            lab = max((k.split("::")[1] for k in sw), key=lambda k: T[(T.variant == k) & T.period.isin(P3_)].cagr_after_tax.min())
            if lab == "no switch":
                spec["switch"] = False
            else:
                spec["over"]["switch"] = {"ma": 200, "buffer": float(lab.split("buffer ")[1].rstrip("%")) / 100}
            parts.append(lab)
        uni = [t for t in (300, 200) if c.get(f"universe_{t}_better")]
        if len(uni) > 1:
            T = pd.read_csv(RES / "q4_universe.csv")
            uni = [max(uni, key=lambda t: T[(T.variant == f"top {t}") & T.period.isin(P3_)].cagr_after_tax.min())]
        fund = c.get("q9_better_filter")
        return spec, parts, (uni[0] if uni else 500), fund

    def final(self):
        spec, parts, uni, fund = self.final_spec()
        if uni != 500:
            cfg = copy.deepcopy(self.cfg)
            cfg["audit"]["universe"]["top"] = uni
            r2 = R2(Ctx(cfg, X=derive(cfg, self.ctx.raw, cfg["audit"].get("data_end"))))
            parts.append(f"top {uni} universe")
        else:
            r2 = self.r2
        if fund:
            from .fundamentals_filters import filter_mask
            ok = filter_mask(self, fund)
            spec["buy_ok"] = ok if "buy_ok" not in spec else (spec["buy_ok"] & ok)
            parts.append(f"fundamental filter {fund}")
        label = "FINAL (chosen after seeing the data): " + " + ".join(parts)
        print(label, flush=True)
        rows, runs = table(r2, label, "final", **spec)
        base, bruns = table(self.r2, "base A (5 positions)", "final")
        frows = []
        for per, (s, e) in PERIODS.items():
            dates = runs[per][0]["dates"]
            v, aft = self.fund("Nifty500 Momentum 50 TRI", s, e, self.cap, self.ctx.a["momentum_fund_expense"], dates,
                               self.ctx.a["tax"]["ltcg_exempt"])
            yr, _ = yearly(v, dates)
            frows.append({"question": "final", "variant": "Momentum 50 fund (TRI - 0.5%)", "period": per,
                          "cagr_after_tax": cagr(aft, self.cap, dates), "max_dd": float(drawdown(v).min()),
                          "worst_year": float(yr.min())})
        ST = []
        for nm, rr in (("final", runs), ("base A", bruns)):
            for w, (ret, dd) in stress(rr["full"][0]["equity"], rr["full"][0]["dates"]).items():
                ST.append({"portfolio": nm, "window": w, "return": ret, "max_dd": dd})
        pd.DataFrame(ST).to_csv(RES / "final_stress.csv", index=False)
        pd.DataFrame(rows + base + frows).to_csv(RES / "final.csv", index=False)
        self.save_choice("final_label", label)
        self._final_runs = (runs, bruns)
        self.charts(runs, bruns)

    def charts(self, runs, bruns):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(2, 1, figsize=(11, 7.5), sharex=True, gridspec_kw={"height_ratios": [3, 1.2]})
        pre_f, pre_b = runs["full"][0], bruns["full"][0]
        ser = self.ctx.X["tri"]["Nifty500 Momentum 50 TRI"].reindex(pre_f["dates"]).ffill()
        fund = self.cap * ser.to_numpy() / ser.iloc[0] * (1 - 0.005) ** (np.arange(len(ser)) / 252)
        for e, lab, col in ((pre_f["equity"], "final combined (chosen after seeing data)", "#1f4e9c"),
                            (pre_b["equity"], "base A, 5 positions", "#c0504d"), (fund, "Momentum 50 TRI - 0.5%", "#7f7f7f")):
            ax[0].plot(pre_f["dates"], e, lw=1.2, label=lab, color=col)
            ax[1].plot(pre_f["dates"], drawdown(e) * 100, lw=0.9, color=col)
        for p in ("2013-01-01", "2020-01-01"):
            for a_ in ax:
                a_.axvline(pd.Timestamp(p), color="#bbb", lw=0.8, ls="--")
        ax[0].set_yscale("log")
        ax[0].set_ylabel("Rs, log scale, before tax")
        ax[0].legend(fontsize=8, frameon=False)
        ax[0].set_title("Full period from Rs 1 lakh (dashed lines: P1 | P2 | P3)")
        ax[1].set_ylabel("drawdown %")
        fig.tight_layout()
        fig.savefig(CH / "final_vs_base_vs_fund.png", dpi=110)
        plt.close(fig)
        T = pd.read_csv(RES / "q2_positions.csv")
        fig, ax = plt.subplots(figsize=(9, 4.2))
        per = ["P1", "P2", "P3", "full"]
        ns = T.variant.unique()
        w = 0.8 / len(ns)
        for k, nm in enumerate(ns):
            v = [T[(T.variant == nm) & (T.period == p)].cagr_after_tax.iloc[0] * 100 for p in per]
            ax.bar(np.arange(4) + k * w, v, w, label=nm)
        ax.set_xticks(np.arange(4) + w * (len(ns) - 1) / 2, per)
        ax.axhline(0, color="#444", lw=0.6)
        ax.set_ylabel("CAGR after tax, %")
        ax.set_title("Q2: number of positions, after-tax CAGR by period")
        ax.legend(fontsize=8, frameon=False, ncol=5)
        fig.tight_layout()
        fig.savefig(CH / "q2_positions.png", dpi=110)
        plt.close(fig)


def main(cfg, job="all"):
    st = Study(cfg)
    jobs = ["q1", "q2", "q3", "q4", "q5", "q6", "q7", "q8", "q9", "final"] if job == "all" else job.split(",")
    for j in jobs:
        t0 = time.time()
        getattr(st, "q8_save" if j == "q8" else j)()
        print(f"[{j} done in {(time.time() - t0) / 60:.1f} min]", flush=True)
