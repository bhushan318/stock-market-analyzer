"""Integrity tests 1-4, 6, 7 on the real data (5 = synthetic, tests/test_audit_engine.py).

    python -m trader audit run integrity     -> AUDIT/01_integrity_tests.md
Each check returns (passed: bool, text). Tests run on the same cached raw data the backtest uses.
"""

import subprocess
import sys

import numpy as np
import pandas as pd

from .. import ROOT
from . import signals
from .data import decision_dates, derive, load_raw

OUT = ROOT / "AUDIT"
KEYS = ("mom", "elig", "rank", "veto")


def _same(x, y):
    x, y = np.asarray(x, float), np.asarray(y, float)
    return np.array_equal(np.isnan(x), np.isnan(y)) and np.allclose(np.nan_to_num(x), np.nan_to_num(y), rtol=1e-9, atol=1e-9)


def t1_lookahead(cfg, raw, X, n=10, seed=7):
    """(a) truncation: signals on date d computed from data cut at d == signals from the full data.
    (b) shift: event data 1 session later -> how many B decisions change, and why."""
    a = cfg["audit"]
    cal = X["cal"]
    dec = decision_dates(cal)
    dec = dec[(dec >= 260) & (dec < len(cal) - 1)]
    full = signals.compute(X, a, dec)
    rng = np.random.default_rng(seed)
    pick = np.sort(rng.choice(np.arange(len(dec)), n, replace=False))
    lines, ok = [], True
    for k in pick:
        d = cal[dec[k]]
        Xt = derive(cfg, raw, end=d)
        dt = decision_dates(Xt["cal"])
        St = signals.compute(Xt, a, np.array([len(Xt["cal"]) - 1]))
        res = {key: _same(full[key][k], St[key][0]) for key in KEYS}
        res.update({f"pts_{s}": _same(full["pts"][s][k], St["pts"][s][0]) for s in "bcde"})
        good = all(res.values())
        ok &= good
        latest = {"prices": Xt["cal"][-1].date(), "F&O": max([x for x in Xt["fno_dates"] if x <= d], default=None),
                  "announcements known": max([v[3] for v in Xt["veto_log"]], default=None)}
        lines.append(f"| {d.date()} | {'PASS' if good else 'FAIL ' + str([k_ for k_, v in res.items() if not v])} | "
                     f"{latest['prices']} | {pd.Timestamp(latest['F&O']).date() if latest['F&O'] is not None else '-'} | "
                     f"{latest['announcements known']} |")
    txt = ("**(a) Truncation.** For 10 random decision dates the inputs were rebuilt from data cut at that date "
           "(`derive(end=d)`) and every stage-1/2/3 signal compared with the full-data run.\n\n"
           "| decision date | result | latest price row used | latest F&O row | latest veto announcement used (timestamp) |\n"
           "|---|---|---|---|---|\n" + "\n".join(lines))
    # (b) shift event + fundamental data one session later
    sh = signals.compute(signals.shift_events(X), a, dec)
    sw = signals.market_switch(X["n5"], a["switch"]["ma"], a["switch"]["buffer"])
    sector = X["sector"]
    p0 = signals.make_plan(full, a, dec, sector, "B", switch=sw)
    p1 = signals.make_plan(sh, a, dec, sector, "B", switch=sw)
    changed, tot = 0, 0
    for k, i in enumerate(dec):
        b0, b1 = p0(i, {})[1], p1(i, {})[1]
        tot += 1
        changed += set(b0) != set(b1)
    txt += (f"\n\n**(b) Shift.** With deals, promoter and veto announcements, F&O ban, delivery % and F&O OI all moved "
            f"one session later, the top-5 buy list of B changes on {changed} of {tot} decision dates "
            f"({changed / tot:.0%}). Changes are expected (the evidence points use the latest day's delivery % and OI, "
            f"and events arriving in the final session move out of the window); a large share would mean the strategy "
            f"leans on same-day data. Price-based momentum is not shifted (prices of day d are known at 20:00 on d).")
    return ok, txt, changed / tot


def t2_survivorship(cfg, X):
    uni = X["universe"]
    a = cfg["audit"]
    i0 = X["cal"].searchsorted(pd.Timestamp(a["in_sample"][0]))
    ever = uni.iloc[i0:].any()
    names = set(ever[ever].index)
    gone = set(X["delisted"].index) & names
    today = set(pd.read_csv(ROOT / "universes" / "nifty500_2026-11.csv")["Symbol"].str.strip())
    not_now = names - today
    ok = len(gone) > 0 and len(not_now) > 0
    txt = (f"Stocks that were in the backtest universe at some date since {a['in_sample'][0]}: **{len(names)}**. "
           f"Of these, **{len(gone)}** stopped trading before the end of the data (delisted, merged or suspended), and "
           f"**{len(not_now)}** are not in today's Nifty 500. Examples of delisted names: {', '.join(sorted(gone)[:15])}.")
    return ok, txt


def t3_corporate_actions(cfg, raw, X):
    import re
    want = [("RELIANCE", "bonus"), ("INFY", "bonus"), ("TCS", "bonus"), ("HDFCBANK", "split"), ("ITC", "bonus"),
            ("WIPRO", "bonus"), ("MAZDOCK", "split")]
    ca = raw["ca"]
    cal, syms = X["cal"], list(X["syms"])
    C, Craw = X["C"], X["Craw"]
    ev = raw["events"]
    rows, ok, n = [], True, 0
    for sym, kind in want:
        if sym not in syms or n >= 5:
            continue
        sub = ca[(ca.symbol == sym) & ca.subject.str.contains("Bonus" if kind == "bonus" else "Split", case=False)]
        sub = sub[(sub.date >= cal[1]) & (sub.date <= cal[-1])]
        if sub.empty:
            continue
        r = sub.iloc[-1]
        s = r.subject
        if kind == "bonus":
            m = re.search(r"(\d+)\s*:\s*(\d+)", s)
            a_, b_ = int(m.group(1)), int(m.group(2))
            exp = b_ / (a_ + b_)
        else:
            m = re.search(r"Rs\.?\s*(\d+(?:\.\d+)?)\D+?Rs\.?\s*(\d+(?:\.\d+)?)", s)
            exp = float(m.group(2)) / float(m.group(1))
        k = cal.searchsorted(r.date)
        j = syms.index(sym)
        raw_ratio = Craw[k, j] / Craw[k - 1, j]
        adj_ret = C[k, j] / C[k - 1, j] - 1
        det = ev[(ev.symbol == sym) & (ev.date == cal[k])]
        f = det.factor.iloc[0] if len(det) else np.nan
        good = abs(np.log(f / exp)) < 0.04 if f == f else False
        good &= abs(adj_ret) < 0.10
        ok &= good
        n += 1
        rows.append(f"| {sym} | {r.date.date()} | {s[:60]} | {exp:.3f} | {f:.3f} | {raw_ratio:.3f} | {adj_ret:+.2%} | "
                    f"{'PASS' if good else 'FAIL'} |")
    # coverage: corporate-action splits/bonuses for universe stocks vs detected events
    cas = ca[ca.subject.str.contains("Bonus|Split", case=False) & ca.symbol.isin(syms)]
    cas = cas[(cas.date >= cal[0]) & (cas.date <= cal[-1])]
    evk = set(zip(ev.symbol, ev.date))
    hit = sum(((s_, cal[min(cal.searchsorted(d_), len(cal) - 1)]) in evk) for s_, d_ in zip(cas.symbol, cas.date))
    txt = ("| stock | ex-date | NSE corporate action | expected factor | detected factor | raw close ratio | adjusted return | result |\n"
           "|---|---|---|---|---|---|---|---|\n" + "\n".join(rows) +
           f"\n\nCoverage: of {len(cas)} NSE split/bonus actions for symbols in the panel, {hit} ({hit / max(len(cas), 1):.0%}) "
           f"were detected by the opening-gap method on the ex-date (misses are mostly stocks that did not trade that day, "
           f"small bonuses below the 22% detection threshold, or actions on stocks outside the liquid set).")
    return ok, txt, hit / max(len(cas), 1)


def t4_momentum30(cfg, raw, X):
    import sqlite3
    from .fetch import DB
    con = sqlite3.connect(DB)
    n200 = [r[0] for r in con.execute("SELECT symbol FROM lists WHERE list='nifty200'")]
    off = {r[0] for r in con.execute("SELECT symbol FROM lists WHERE list='mom30'")}
    cal, syms = X["cal"], list(X["syms"])
    C = X["Cdf"].ffill(limit=5)
    out = []
    for cutoff in ("2026-05-29", "2026-04-30", "2026-06-30"):
        k = cal.searchsorted(pd.Timestamp(cutoff), side="right") - 1
        cols = [s for s in n200 if s in syms]
        Cc = C[cols].iloc[:k + 1]
        vol = np.log(Cc / Cc.shift(1)).iloc[-252:].std() * np.sqrt(252)
        res = {}
        for skip in (21, 0):
            r12 = Cc.iloc[-1 - skip] / Cc.iloc[-253] - 1
            r6 = Cc.iloc[-1 - skip] / Cc.iloc[-127] - 1
            z = lambda s: (s - s.mean()) / s.std()  # noqa: E731
            sc = (z(r12 / vol) + z(r6 / vol)) / 2
            top = set(sc.sort_values(ascending=False).index[:30])
            res[skip] = len(top & off)
        out.append((cutoff, cal[k].date(), res[21], res[0]))
    miss = len([s for s in n200 if s not in syms])
    best = max(max(o[2], o[3]) for o in out)
    ok = best >= 15
    txt = ("Official Nifty200 Momentum 30 list = latest semi-annual rebalance (fetched 2026-11-28; NSE's data cut-off "
           "for the June rebalance is the end of May). Our score on today's Nifty 200 members:\n\n"
           "| data cut-off | session used | overlap, our 12-1 & 6-1 (brief) | overlap, 12 & 6 months without skip (NSE style) |\n"
           "|---|---|---|---|\n" + "\n".join(f"| {c} | {d} | {a_}/30 | {b_}/30 |" for c, d, a_, b_ in out) +
           f"\n\n{miss} Nifty 200 members are not in our panel (recent listings). Differences expected: NSE uses "
           "today's free-float caps for eligibility, 6/12-month returns without skipping the last month, caps weights, "
           "and requires a stock to be in the Nifty 200 on the cut-off date (we use today's members).")
    return ok, txt, out


def t6_determinism(ctx):
    r1 = ctx.run("B", "2019-01-01", None, tax_on=True)
    r2 = ctx.run("B", "2019-01-01", None, tax_on=True)
    rr = [ctx.run("R", "2019-01-01", None, tax_on=True, rng=np.random.default_rng(5))["equity"] for _ in range(2)]
    ok = np.array_equal(r1["equity"], r2["equity"]) and r1["trades"] == r2["trades"] and np.array_equal(rr[0], rr[1])
    return ok, (f"B out-of-sample run twice: identical equity ({len(r1['equity'])} days) and trades ({len(r1['trades'])}). "
                f"Random portfolio with the same seed twice: identical. -> {'PASS' if ok else 'FAIL'}")


def t7_parity():
    txt = ("The paper-trading job on the Pi (`trader/paper.py`) runs a different, weekly momentum strategy "
           "(Gate 1 'combo' rank, top 5, sell below rank 50) and has made one decision (2026-11-27). "
           "The strategy in the brief has never been paper-traded, so there are no paper decisions to reproduce and "
           "no shared code path to check. **FAIL (cannot be satisfied with what exists).** To fix: the paper job "
           "must call `trader.audit.signals.compute` + `make_plan` on the Pi's data, and this test then re-runs the "
           "backtest for the last 4 paper decision dates.")
    return False, txt


def pytest_engine():
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_audit_engine.py", "tests/test_audit_rules.py"],
                       cwd=ROOT, capture_output=True, text=True)
    return r.returncode == 0, r.stdout[-1500:]


def run_all(cfg, ctx):
    raw = ctx.raw  # the SAME snapshot the backtest uses (the trial run re-read a DB still being written)
    X = ctx.X
    res = {}
    print("  integrity 5 (pytest) ...", flush=True)
    res[5] = pytest_engine()
    print("  integrity 2 ...", flush=True)
    res[2] = t2_survivorship(cfg, X)
    print("  integrity 3 ...", flush=True)
    ok3, txt3, cov = t3_corporate_actions(cfg, raw, X)
    res[3] = (ok3, txt3)
    print("  integrity 4 ...", flush=True)
    ok4, txt4, _ = t4_momentum30(cfg, raw, X)
    res[4] = (ok4, txt4)
    print("  integrity 6 ...", flush=True)
    res[6] = t6_determinism(ctx)
    res[7] = t7_parity()
    print("  integrity 1 (10 truncated rebuilds, slow) ...", flush=True)
    ok1, txt1, shift_share = t1_lookahead(cfg, raw, X)
    res[1] = (ok1, txt1)
    names = {1: "Look-ahead", 2: "Survivorship", 3: "Corporate actions", 4: "Scoring sanity vs Nifty200 Momentum 30",
             5: "Synthetic engine / costs / tax", 6: "Determinism", 7: "Paper/live parity"}
    md = ["# 01 — Integrity tests", "", f"Run on {pd.Timestamp.now():%Y-%m-%d %H:%M}. Data: "
          f"{X['cal'][0].date()} -> {X['cal'][-1].date()}, {len(X['syms'])} symbols.", "",
          "| # | test | result |", "|---|---|---|"]
    md += [f"| {k} | {names[k]} | {'PASS' if res[k][0] else 'FAIL'} |" for k in sorted(res)]
    for k in sorted(res):
        md += ["", f"## {k}. {names[k]} — {'PASS' if res[k][0] else 'FAIL'}", "",
               res[k][1] if k != 5 else "```\n" + res[k][1] + "\n```"]
    md += ["", "## Data completeness (not a pass/fail test)", "", data_completeness(X)]
    (OUT / "01_integrity_tests.md").write_text("\n".join(md), encoding="utf-8")
    return res


def data_completeness(X):
    import sqlite3
    from .fetch import DB
    con = sqlite3.connect(DB)
    q = lambda s: con.execute(s).fetchall()  # noqa: E731
    lines = []
    for src in ("deals_bulk_daily", "deals_block_daily"):
        n, cap = q(f"SELECT COUNT(*), SUM(rows >= 70) FROM fetch_log WHERE source='{src}' AND status='ok'")[0]
        err = q(f"SELECT COUNT(*) FROM fetch_log WHERE source='{src}' AND status LIKE 'error%'")[0][0]
        lines.append(f"- {src}: {n} days fetched, {cap or 0} days returned exactly 70 rows (possibly truncated), {err} errors")
    for src in ("deliv", "ban", "ann", "ca"):
        r = q(f"SELECT status, COUNT(*) FROM fetch_log WHERE source='{src}' GROUP BY status")
        lines.append(f"- {src}: " + ", ".join(f"{s} {n}" for s, n in r))
    d = X["DELIV"]
    uni = X["universe"]
    cov = (d.notna() & uni).sum(axis=1) / uni.sum(axis=1).replace(0, np.nan)
    by = cov.groupby(cov.index.year).mean()
    lines.append("- delivery % available for universe stocks, by year: " + ", ".join(f"{y}: {v:.0%}" for y, v in by.items()))
    f = X["is_fno"] & uni
    by = (f.sum(axis=1)).groupby(f.index.year).mean()
    lines.append("- average number of universe stocks with F&O, by year: " + ", ".join(f"{y}: {v:.0f}" for y, v in by.items()))
    lines.append(f"- announcements loaded: {X['ann_count']:,}; veto events matched for universe symbols: {len(X['veto_log']):,}; "
                 f"promoter-buy announcements: {int(X['PROM'].sum()):,}; buy-deal stock-days: {int(X['DEAL'].sum()):,}")
    lines.append(f"- dividends rejected as implausible: {len(X['div_rejected'])} (AUDIT/results/dividends_rejected.csv)")
    lines.append(f"- inferred circuit days in the panel: upper {int(X['LOCK_UP'].sum()):,}, lower {int(X['LOCK_DN'].sum()):,}")
    return "\n".join(lines)
