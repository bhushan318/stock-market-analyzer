"""Audit round 3 (AUDIT/round3/): checks on the round-2 final configuration, chosen after seeing the data:
10 positions, shortlist 25, sell when momentum rank > 40, NO price stop, vetoes, market switch 2%, monthly.

    python -m trader audit r3 [robust|nostop|selection|small|q10|q11|q12|all]

Periods, costs, tax, data and engine are those of rounds 1-2 (round2.PERIODS). "Below the fund" = after-tax
CAGR lower than the Nifty500 Momentum 50 TRI - 0.5% held throughout, taxed once at redemption.
Pre-registered (from the brief):
  1 robustness   costs x2, slippage x2, +1 day execution delay, 12 start months, neighbours one at a time
                 (positions 8/12, shortlist 20/30, hold rank 30/50), percentile vs 1,000 random portfolios with
                 the same rank-only exit (same seeds as round-2 Q5 (ii), so their median must reproduce)
  2 no-stop risk worst close-to-entry loss of every position while held; counts below -25/-40/-60%; what a
                 -15% stop would have given on those positions; worst month; safety net = rank exit + -30% stop,
                 chosen only if it does not lose to the final configuration in any of P1, P2, P3
  3 selection    re-run the round-2 rules (best position count by highest minimum, then best exit among those
                 that beat the base exit in every period) on P1 + P2 only, and look at P3
  4 small stocks positions outside the top 200 by 6-month median turnover on their signal day: slippage
                 assumption vs median daily high-low range, inferred circuit days held, slippage x3 on them only
"""

import json
import time

import numpy as np
import pandas as pd

from .. import ROOT
from .round2 import P3_, PERIODS, RES as R2RES, Study, cagr, cfg_n, random_runs, table, turnover_rank
from .run import drawdown

OUT = ROOT / "AUDIT" / "round3"
RES, CH = OUT / "results", OUT / "charts"
MOM = "Nifty500 Momentum 50 TRI"
FINAL_OVER = {**cfg_n(10), "stop_pct": None}
FINAL = {"over": FINAL_OVER}
N_RANDOM = 1000
Q5_II_SEED = 5010   # round-2 Q5 seed for exit (ii): 5000 + 10 x 1 + period index


def positions(ctx, post):
    """Closed trades + open positions of one run -> list of dicts with entry/exit index and adjusted entry price."""
    M = ctx.X["M"]
    out = []
    for t in post["trades"]:
        if t["reason"] == "trim":
            continue
        out.append({"j": t["j"], "ei": t["entry_i"], "xi": t["exit_i"], "px": t["entry_px_raw"] * M[t["entry_i"], t["j"]],
                    "exit_px": t["exit_px_raw"] * M[t["exit_i"], t["j"]], "ret": t["ret"], "pnl": t["pnl"],
                    "cost": t["cost"], "reason": t["reason"], "open": False})
    pnl = dict(post["open_pnl"])
    for j, p in post["open"].items():
        out.append({"j": j, "ei": p["bi"], "xi": post["i1"], "px": p["px"], "exit_px": np.nan,
                    "ret": pnl.get(j, 0.0) / p["cost"], "pnl": pnl.get(j, 0.0), "cost": p["cost"],
                    "reason": "open at end", "open": True})
    return out


class R3:
    def __init__(self, cfg):
        RES.mkdir(parents=True, exist_ok=True)
        CH.mkdir(parents=True, exist_ok=True)
        self.st = Study(cfg)
        self.ctx, self.r2, self.cap = self.st.ctx, self.st.r2, self.st.cap
        p = RES / "choices.json"
        self.choices = json.load(open(p)) if p.exists() else {}
        self.fund = {}
        for per, (s, e) in PERIODS.items():
            i0, i1 = self.ctx.span(s, e)
            dates = self.ctx.cal[i0:i1]
            v, aft = self.st.fund(MOM, s, e, self.cap, self.ctx.a["momentum_fund_expense"], dates,
                                  self.ctx.a["tax"]["ltcg_exempt"])
            self.fund[per] = {"cagr_after_tax": cagr(aft, self.cap, dates), "max_dd": float(drawdown(v).min())}

    def save_choice(self, k, v):
        self.choices[k] = v
        json.dump(self.choices, open(RES / "choices.json", "w"), indent=1, default=str)

    def flag(self, rows):
        for r in rows:
            f = self.fund[r["period"]]["cagr_after_tax"]
            r["fund_cagr_after_tax"] = f
            r["below_fund"] = bool(r["cagr_after_tax"] < f)
        return rows

    # 1 ------------------------------------------------------------------
    def robust(self):
        print("R3.1 robustness ...", flush=True)
        a = self.ctx.a
        o = FINAL_OVER
        checks = [("final (base)", {}), ("costs x2", {"cost_mult": 2.0}), ("slippage x2", {"slippage": 2 * a["slippage"]}),
                  ("execution delay +1 day", {"delay_days": 1}),
                  ("positions 8", {"slots": 8}), ("positions 12", {"slots": 12}),
                  ("shortlist 20", {"shortlist": 20}), ("shortlist 30", {"shortlist": 30}),
                  ("hold rank 30", {"hold_rank": 30}), ("hold rank 50", {"hold_rank": 50})]
        rows = []
        for lab, ch in checks:
            rr, _ = table(self.r2, lab, "R3.1", over={**o, **ch})
            rows += self.flag(rr)
        # 12 start months, each period
        S = []
        for per, (s, e) in PERIODS.items():
            st = pd.Timestamp(s)
            for k in range(12):
                s2 = (st + pd.DateOffset(months=k)).date().isoformat()
                pre = self.r2.run(s2, e, tax_on=False, log=False, **FINAL)
                post = self.r2.run(s2, e, tax_on=True, log=False, **FINAL)
                S.append({"period": per, "start": s2, "cagr_after_tax": cagr(post["liq_after_tax"], self.cap, post["dates"]),
                          "max_dd": float(drawdown(pre["equity"]).min())})
        S = pd.DataFrame(S)
        S.to_csv(RES / "r3_1_start_months.csv", index=False)
        for per, g in S.groupby("period", sort=False):
            r = {"question": "R3.1", "variant": "12 start months: worst", "period": per,
                 "cagr_after_tax": g.cagr_after_tax.min(), "max_dd": g.max_dd.min(),
                 "best_cagr_after_tax": g.cagr_after_tax.max(), "best_max_dd": g.max_dd.max(),
                 "start_of_worst": g.start[g.cagr_after_tax.idxmin()]}
            rows += self.flag([r])
            print(f"  start months {per}: CAGR {g.cagr_after_tax.min():+.1%} .. {g.cagr_after_tax.max():+.1%}, "
                  f"max DD {g.max_dd.min():.0%} .. {g.max_dd.max():.0%}", flush=True)
        # random portfolios with the same rank-only exit
        base = {r["period"]: r for r in rows if r["variant"] == "final (base)"}
        for k, per in enumerate(PERIODS):
            t0 = time.time()
            R = random_runs(self.r2, per, N_RANDOM, Q5_II_SEED + k, **FINAL)
            R.to_csv(RES / f"r3_1_random_{per}.csv", index=False)
            v = base[per]["cagr_after_tax"]
            rows.append({"question": "R3.1", "variant": f"random x{N_RANDOM}, same rank-only exit", "period": per,
                         "cagr_after_tax": float(R.cagr_after_tax.median()), "random_p10": float(R.cagr_after_tax.quantile(0.1)),
                         "random_p90": float(R.cagr_after_tax.quantile(0.9)),
                         "final_percentile": float((R.cagr_after_tax < v).mean()),
                         "random_share_beating_fund": float((R.cagr_after_tax > self.fund[per]["cagr_after_tax"]).mean())})
            print(f"  random {per}: median {R.cagr_after_tax.median():+.1%}, final at percentile "
                  f"{(R.cagr_after_tax < v).mean():.1%} ({time.time() - t0:.0f}s)", flush=True)
        for per, f in self.fund.items():
            rows.append({"question": "R3.1", "variant": "Momentum 50 fund (TRI - 0.5%), tax at redemption", "period": per, **f})
        T = pd.DataFrame(rows)
        T.to_csv(RES / "r3_1_robustness.csv", index=False)
        bad = T[T.get("below_fund", False) == True]  # noqa: E712
        self.save_choice("r3_1_checks_below_fund", sorted({f"{r.variant} ({r.period})" for r in bad.itertuples()}))

    # 2 ------------------------------------------------------------------
    def nostop(self):
        print("R3.2 no-stop risk ...", flush=True)
        X, C, O = self.ctx.X, self.ctx.base_D["C"], self.ctx.X["O"]
        syms = X["syms"]
        rows, allpos, months = [], [], []
        for per, (s, e) in PERIODS.items():
            pre = self.r2.run(s, e, tax_on=False, **FINAL)
            post = self.r2.run(s, e, tax_on=True, **FINAL)
            P = positions(self.ctx, post)
            for p in P:
                j, ei, xi, px = p["j"], p["ei"], p["xi"], p["px"]
                path = C[ei:xi, j] / px - 1
                if not p["open"] and p["exit_px"] == p["exit_px"]:
                    path = np.r_[path, p["exit_px"] / px - 1]
                k = int(np.nanargmin(path)) if np.isfinite(path).any() else 0
                p["worst"] = float(np.nanmin(path)) if np.isfinite(path).any() else 0.0
                p["worst_date"] = self.ctx.cal[min(ei + k, len(self.ctx.cal) - 1)].date()
                p["price_ret"] = float(path[-1]) if len(path) else 0.0
                # what a -15% stop (close <= entry x 0.85, sold at the next open) would have given
                hit = np.where(C[ei:xi, j] <= px * 0.85)[0]
                p["stop15_ret"] = np.nan
                if len(hit):
                    kk = ei + hit[0] + 1
                    while kk < len(O) - 1 and np.isnan(O[kk, j]):
                        kk += 1
                    p["stop15_ret"] = float(O[kk, j] * (1 - self.ctx.a["slippage"]) / px - 1) if kk < len(O) else np.nan
                p["period"] = per
                allpos.append(p)
            W = np.array([p["worst"] for p in P])
            r = {"period": per, "positions": len(P), "worst_median": float(np.median(W)),
                 "worst_p90": float(np.quantile(W, 0.10)), "worst_p99": float(np.quantile(W, 0.01)), "worst_min": float(W.min())}
            for th in (0.25, 0.40, 0.60):
                g = [p for p in P if p["worst"] < -th]
                st_ = [p for p in g if p["stop15_ret"] == p["stop15_ret"]]
                r[f"n_fell_gt{int(th * 100)}"] = len(g)
                r[f"fell_gt{int(th * 100)}_avg_final_ret"] = float(np.mean([p["price_ret"] for p in g])) if g else np.nan
                r[f"fell_gt{int(th * 100)}_avg_ret_with_stop15"] = float(np.mean([p["stop15_ret"] for p in st_])) if st_ else np.nan
                r[f"fell_gt{int(th * 100)}_extra_loss_vs_stop15"] = float(np.mean([p["stop15_ret"] - p["price_ret"] for p in st_])) if st_ else np.nan
                r[f"fell_gt{int(th * 100)}_extra_loss_inr"] = float(sum((p["stop15_ret"] - p["price_ret"]) * p["cost"] for p in st_))
            hit = [p for p in P if p["stop15_ret"] == p["stop15_ret"]]
            r["n_would_hit_stop15"] = len(hit)
            r["hit_stop15_later_beat_stop"] = int(sum(p["price_ret"] > p["stop15_ret"] for p in hit))
            r["hit_stop15_net_gain_from_no_stop_inr"] = float(sum((p["price_ret"] - p["stop15_ret"]) * p["cost"] for p in hit))
            eq = pd.Series(pre["equity"], index=pre["dates"])
            me = eq.groupby([eq.index.year, eq.index.month]).last()
            mret = me / me.shift(1).fillna(eq.iloc[0]) - 1
            r["worst_calendar_month"] = float(mret.min())
            r["worst_calendar_month_which"] = "%d-%02d" % mret.idxmin()
            r["worst_21_session_loss"] = float((eq / eq.shift(21) - 1).min())
            rows.append(r)
            months.append(mret.rename(per))
        R = pd.DataFrame(rows)
        R.to_csv(RES / "r3_2_nostop_summary.csv", index=False)
        full = [p for p in allpos if p["period"] == "full"]
        full.sort(key=lambda p: p["worst"])
        pd.DataFrame([{"symbol": syms[p["j"]], "entry": self.ctx.cal[p["ei"]].date(), "worst_close_date": p["worst_date"],
                       "worst_from_entry": p["worst"], "exit": (self.ctx.cal[p["xi"]].date() if not p["open"] else "open"),
                       "final_price_return": p["price_ret"], "with_stop15": p["stop15_ret"], "exit_reason": p["reason"],
                       "pnl_inr": p["pnl"]} for p in full]).to_csv(RES / "r3_2_positions_full.csv", index=False)
        # pre-registered safety net
        base, _ = table(self.r2, "final: rank exit only", "R3.2", **FINAL)
        net, _ = table(self.r2, "rank exit + -30% catastrophic stop", "R3.2", over={**FINAL_OVER, "stop_pct": 0.30})
        b = {r["period"]: r["cagr_after_tax"] for r in base}
        ok = all(r["cagr_after_tax"] >= b[r["period"]] for r in net if r["period"] in P3_)
        self.save_choice("r3_2_safety_net_chosen", ok)
        pd.DataFrame(self.flag(base + net)).to_csv(RES / "r3_2_safety_net.csv", index=False)
        print(f"  safety net chosen: {ok}", flush=True)

    # 3 ------------------------------------------------------------------
    def selection(self):
        print("R3.3 selection-bias estimate ...", flush=True)
        q2 = pd.read_csv(R2RES / "q2_positions.csv")
        q5 = pd.read_csv(R2RES / "q5_exits.csv")
        IS = ["P1", "P2"]
        mins = q2[q2.period.isin(IS)].groupby("variant").cagr_after_tax.min()
        n = int(mins.idxmax().split()[0])
        if n != 10:  # round-2 Q5 ran at 10 positions; another count would need its own exit runs
            rows = []
            for lab, spec in self.st.exit_specs(n).items():
                rr, _ = table(self.r2, lab, "R3.3", **spec)
                rows += rr
            q5 = pd.DataFrame(rows)
        piv = q5.pivot_table(index="variant", columns="period", values="cagr_after_tax")
        base_lab = [v for v in piv.index if v.startswith("i base")][0]
        better = [v for v in piv.index if v != base_lab and all(piv.loc[v, p] > piv.loc[base_lab, p] for p in IS)]
        pick = max(better, key=lambda v: piv.loc[v, IS].min()) if better else base_lab
        full_pick = max([v for v in piv.index if v != base_lab and all(piv.loc[v, p] > piv.loc[base_lab, p] for p in P3_)],
                        key=lambda v: piv.loc[v, list(P3_)].min(), default=base_lab)
        # all candidates seen by the procedure: 5 position counts + 3 alternative exits
        cand = q2.pivot_table(index="variant", columns="period", values="cagr_after_tax")
        cand = pd.concat([cand, piv.drop(index=base_lab)])
        rows = []
        for v in cand.index:
            rows.append({"candidate": v, **{p: cand.loc[v, p] for p in ("P1", "P2", "P3", "full")},
                         "P1P2_min": cand.loc[v, IS].min(), "P1P2_mean": cand.loc[v, IS].mean()})
        T = pd.DataFrame(rows).sort_values("P1P2_min", ascending=False)
        T.to_csv(RES / "r3_3_candidates.csv", index=False)
        med_is, med_p3 = T.P1P2_mean.median(), T.P3.median()
        res = {"best_n_on_P1P2": n, "best_n_P1P2_min": float(mins.max()), "exits_beating_base_on_P1P2": better,
               "pick_on_P1P2": f"{n} positions + {pick}", "pick_on_P1P2P3_round2": f"10 positions + {full_pick}",
               "same_choice": bool(n == 10 and pick == full_pick), "pick_P1P2": [float(piv.loc[pick, p]) for p in IS],
               "pick_P3": float(piv.loc[pick, "P3"]), "fund_P3": self.fund["P3"]["cagr_after_tax"],
               "pick_P3_rank_of_candidates": int((T.P3 > piv.loc[pick, "P3"]).sum() + 1), "n_candidates": len(T),
               "pick_lead_over_median_candidate_P1P2": float(piv.loc[pick, IS].mean() - med_is),
               "pick_lead_over_median_candidate_P3": float(piv.loc[pick, "P3"] - med_p3)}
        self.save_choice("r3_3", res)
        json.dump(res, open(RES / "r3_3_selection.json", "w"), indent=1)
        print("  " + json.dumps(res), flush=True)

    # 4 ------------------------------------------------------------------
    def small(self):
        print("R3.4 small-stock effect ...", flush=True)
        X = self.ctx.X
        rk = turnover_rank(X)
        H, L, Cr = (pd.DataFrame(X[k]) for k in ("H", "L", "C"))
        rng_ = ((H - L) / Cr).where(Cr > 0)
        med_pre = rng_.rolling(126, min_periods=60).median().to_numpy()
        rngv = rng_.to_numpy()
        lock = X["LOCK_UP"] | X["LOCK_DN"]
        slip = self.ctx.a["slippage"]
        rows = []
        for per, (s, e) in PERIODS.items():
            post = self.r2.run(s, e, tax_on=True, **FINAL)
            P = positions(self.ctx, post)
            circ = [(i, j) for i, j, kind, why in post["log"] if "circuit" in str(why)]
            for grp in ("outside top 200", "inside top 200"):
                g = [p for p in P if (rk[p["ei"] - 1, p["j"]] > 200 or np.isnan(rk[p["ei"] - 1, p["j"]])) == (grp == "outside top 200")]
                if not g:
                    continue
                pre_r = [med_pre[p["ei"] - 1, p["j"]] for p in g]
                hold_r = [np.nanmedian(rngv[p["ei"]:max(p["xi"], p["ei"] + 1), p["j"]]) for p in g]
                cd = [int(lock[p["ei"]:p["xi"], p["j"]].sum()) for p in g]
                tot = sum(p["pnl"] for p in P)
                rows.append({"period": per, "group": grp, "positions": len(g),
                             "profit_share": float(sum(p["pnl"] for p in g) / tot) if tot > 0 else np.nan,
                             "slippage_assumed_per_side": slip,
                             "median_daily_high_low_range_126d_before_buy": float(np.nanmean(pre_r)),
                             "median_daily_high_low_range_while_held": float(np.nanmean(hold_r)),
                             "slippage_over_range": slip / float(np.nanmean(pre_r)),
                             "inferred_circuit_days_held": int(sum(cd)), "positions_with_circuit_day": int(sum(c > 0 for c in cd)),
                             "fill_attempts_blocked_by_circuit": int(sum((rk[i - 1, j] > 200 or np.isnan(rk[i - 1, j])) == (grp == "outside top 200")
                                                                         for i, j in circ))})
        pd.DataFrame(rows).to_csv(RES / "r3_4_small_stats.csv", index=False)
        SM = np.where(np.isnan(rk) | (rk > 200), 3.0, 1.0)
        base, _ = table(self.r2, "final", "R3.4", **FINAL)
        x3, _ = table(self.r2, "slippage x3 on stocks outside the top 200", "R3.4", **FINAL, D_extra={"SLIP_MULT": SM})
        pd.DataFrame(self.flag(base + x3)).to_csv(RES / "r3_4_small_slippage.csv", index=False)

    def posdist(self):
        """Per-position returns of the final configuration (after charges, before tax; open positions at liquidation
        value), profit concentration, and the average return per trade implied by the CAGR."""
        print("Position-return distribution ...", flush=True)
        from .run import metrics
        rows, R = [], {}
        cash_rate = self.ctx.a["cash_rate"]
        for per, (s, e) in PERIODS.items():
            pre = self.r2.run(s, e, tax_on=False, **FINAL)
            post = self.r2.run(s, e, tax_on=True, log=False, **FINAL)
            m = metrics(pre, post, self.cap)
            P = positions(self.ctx, pre)
            ret = np.array([p["ret"] for p in P])
            pnl = np.array([p["pnl"] for p in P])
            days = np.array([((self.ctx.cal[min(p["xi"], len(self.ctx.cal) - 1)] - self.ctx.cal[p["ei"]]).days) for p in P])
            R[per] = ret
            srt = np.sort(pnl)[::-1]
            share = {f"profit_share_top{q}pct": float(srt[:max(1, int(round(len(srt) * q / 100)))].sum() / pnl.sum())
                     for q in (5, 10, 20)}
            w, l_ = ret[ret > 0], ret[ret <= 0]
            # implied average return per trade: CAGR_pre ~= turnover x r_trade + cash share x cash rate
            turn, cash_sh = m["turnover_per_yr"], m["time_in_cash"]
            implied = (m["cagr_pre_tax"] - cash_sh * cash_rate) / turn
            cost_w = (np.array([p["cost"] for p in P]))
            rows.append({"period": per, "positions": len(P), "open_at_end": int(sum(p["open"] for p in P)),
                         "mean": ret.mean(), "median": float(np.median(ret)),
                         **{f"p{q}": float(np.percentile(ret, q)) for q in (10, 25, 75, 90, 99)},
                         "win_rate": float((ret > 0).mean()), "avg_win": float(w.mean()), "avg_loss": float(l_.mean()),
                         "avg_hold_months": float(days.mean() / 30.44), "median_hold_months": float(np.median(days) / 30.44),
                         **share, "cagr_pre_tax": m["cagr_pre_tax"], "cagr_after_tax": m["cagr_after_tax"],
                         "turnover_per_yr": turn, "time_in_cash": cash_sh, "positions_per_yr": len(P) / m["years"],
                         "implied_avg_return_per_trade": implied,
                         "cost_weighted_mean_return": float((ret * cost_w).sum() / cost_w.sum())})
        T = pd.DataFrame(rows)
        T.to_csv(RES / "final_position_returns.csv", index=False)
        print(T.round(3).T.to_string(), flush=True)
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        ink, ink2, blue = "#191919", "#666666", "#257de0"
        fig, axs = plt.subplots(2, 2, figsize=(11, 6.4), sharex=True)
        bins = np.arange(-100, 305, 10)
        for ax, per in zip(axs.flat, PERIODS):
            x = R[per] * 100
            over = int((x > 300).sum())
            ax.hist(np.clip(x, -100, 299.9), bins=bins, color=blue, edgecolor="white", linewidth=1)
            ax.axvline(0, color=ink2, lw=0.8)
            r = T[T.period == per].iloc[0]
            ax.set_title(f"{per}: {int(r.positions)} positions, median {r['median']:+.1%}, mean {r['mean']:+.1%}",
                         fontsize=10, color=ink, loc="left")
            if over:
                ax.annotate(f"{over} above +300%\n(max {x.max():+.0f}%)", xy=(297, 0), xytext=(230, ax.get_ylim()[1] * 0.6),
                            fontsize=8, color=ink2, arrowprops={"arrowstyle": "->", "color": ink2, "lw": 0.8})
            for sp in ("top", "right"):
                ax.spines[sp].set_visible(False)
            for sp in ("left", "bottom"):
                ax.spines[sp].set_color(ink2)
            ax.tick_params(colors=ink2, labelsize=8)
            ax.grid(axis="y", color="#e6e6e6", lw=0.6)
            ax.set_axisbelow(True)
        for ax in axs[1]:
            ax.set_xlabel("return per position, % (after charges, before tax; 10-point bins)", fontsize=9, color=ink2)
        for ax in axs[:, 0]:
            ax.set_ylabel("positions", fontsize=9, color=ink2)
        fig.suptitle("Final configuration: per-position returns", fontsize=12, color=ink, x=0.01, ha="left")
        fig.tight_layout()
        fig.savefig(CH / "final_position_returns_hist.png", dpi=120, facecolor="white")
        plt.close(fig)

    def q15(self):
        from .styles import run_q15
        run_q15(self)

    def q10(self):
        from .ml import run_q10
        run_q10(self, use_fund=True)

    def q11(self):
        from .sip import run_q11
        print("Q11 SIP with/without the 200-day switch ...", flush=True)
        run_q11(self)

    def q12(self):
        from .entry import run_q12
        print("Q12 entry timing ...", flush=True)
        run_q12(self)

    def edge(self):
        from .edge import run_edge
        print("Edge probability ...", flush=True)
        run_edge(self)

    def q10nofund(self):  # development run while the Q9 filing download is incomplete
        from .ml import run_q10
        run_q10(self, use_fund=False)


def main(cfg, job="all"):
    st = R3(cfg)
    jobs = ["robust", "nostop", "selection", "small", "q10", "q11", "q12"] if job == "all" else job.split(",")
    for j in jobs:
        t0 = time.time()
        getattr(st, j)()
        print(f"[{j} done in {(time.time() - t0) / 60:.1f} min]", flush=True)
