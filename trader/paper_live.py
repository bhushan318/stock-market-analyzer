"""Paper trading of the audit's final configuration on the Pi (from 2026-11-30). NO real orders, no broker.

    python -m trader paper init         # create the paper books in data/paper_live.db (--force wipes them)
    python -m trader paper run          # daily, systemd timer 20:30 IST: top up inputs, replay, record, Telegram
    python -m trader paper status       # holdings, value, pending orders
    python -m trader paper parity       # re-run the backtest over the paper period, compare every decision
    python -m trader paper simulate     # PC check: past month-ends as the Pi would have seen them, then parity
    python -m trader paper chatid | telegram   # Telegram setup (unchanged, trader/paper.py)

Same code as the backtest, nothing re-implemented:
  inputs      audit.data.load_raw / derive (recent window: config paper.history_start) from market.db (bhavcopy
              collector) + data/audit.db (announcements, F&O ban, corporate actions, Nifty 500 index), topped
              up every run with the same NSE requests and parsers as `audit fetch` (refresh_inputs)
  signals     audit.signals.compute + make_plan (mode A: momentum order), market switch 2%
  fills, tax  audit.engine.run: next-open fills, 0.15% slippage, Zerodha charges, FIFO tax per financial year
Books (config paper.books, Rs 1 lakh each, start in cash): "final" = 10 positions, rank > 40 exit, no stop;
shadows "shadow_5_stop15" (round-1 base A) and "shadow_10_stop15".
Each run replays every book from the paper start through the latest session. The month's decision is taken on
its last session's close; it is final once a session of the next month exists or the run date is in the next
month (the replay then fills it at the next open - the paper record is the same as the backtest would be).
Every decision is stored the first time it is seen, with the data date it was made on; if a later replay gives
a different decision (revised data), it is recorded in `revisions` and reported. `parity` compares the stored
decisions with a fresh backtest re-run (on the PC: full-history audit inputs).
Secrets (TELEGRAM_*) come from .env and are never printed or logged.
"""

import copy
import json
import sqlite3
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

from . import ROOT

SCHEMA = """
CREATE TABLE IF NOT EXISTS books (name TEXT PRIMARY KEY, over TEXT, started TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS decisions (book TEXT, date TEXT, first_seen TEXT, data_through TEXT, switch_on INTEGER,
    sells TEXT, buys TEXT, held TEXT, ranked TEXT, PRIMARY KEY (book, date));
CREATE TABLE IF NOT EXISTS revisions (run_at TEXT, book TEXT, date TEXT, old TEXT, new TEXT);
CREATE TABLE IF NOT EXISTS equity (book TEXT, date TEXT, value REAL, cash_share REAL, PRIMARY KEY (book, date));
CREATE TABLE IF NOT EXISTS holdings (book TEXT, symbol TEXT, shares INTEGER, entry_date TEXT, entry_px REAL,
    cost REAL, value REAL);
CREATE TABLE IF NOT EXISTS trades (book TEXT, symbol TEXT, entry_date TEXT, exit_date TEXT, shares INTEGER,
    entry_px REAL, exit_px REAL, pnl REAL, ret REAL, reason TEXT);
CREATE TABLE IF NOT EXISTS pending (book TEXT, side TEXT, symbol TEXT, reason TEXT, decided TEXT);
CREATE TABLE IF NOT EXISTS runs (run_at TEXT, data_through TEXT, note TEXT);
"""


def connect(cfg, db=None):
    con = sqlite3.connect(db or ROOT / cfg["paper"]["db"])
    con.executescript(SCHEMA)
    return con


# ---------------------------------------------------------------- inputs

def refresh_inputs(cfg, today=None):
    """Top up data/audit.db (announcements -> vetoes, F&O ban, corporate actions -> dividends, Nifty 500 index ->
    market switch) with the same requests/parsers as `audit fetch`. Windows touching the last 6 days are
    fetched again on every run (a window fetched before its items were published is incomplete).
    Returns a list of problems (empty = all fine)."""
    from auditor import fetch
    pc = cfg["paper"]
    today = today or date.today()
    anc, ianc = date.fromisoformat(pc["inputs_anchor"]), date.fromisoformat(pc["index_anchor"])
    recent = (today - timedelta(days=6)).isoformat()
    con = fetch.connect()
    for src in ("ann", "ca"):
        con.execute("DELETE FROM fetch_log WHERE source=? AND substr(ref, 12) >= ?", (src, recent))
    con.execute("DELETE FROM fetch_log WHERE source='ban' AND ref >= ? AND status != 'ok'", (recent,))
    for a_, b_ in fetch._windows(ianc, today, 360):
        if b_.isoformat() >= recent:
            con.execute("DELETE FROM fetch_log WHERE source='index' AND ref LIKE ?", (f"%|{a_}",))
    con.commit()
    fetch.fetch_api("ann", fetch.url_ann, fetch.parse_ann_api, "ann_hist", anc, today, 3)
    fetch.fetch_daily_files("ban", fetch.url_ban, fetch.parse_ban, "fo_ban", anc, today)
    fetch.fetch_api("ca", fetch.url_ca, fetch.parse_ca_api, "corp_actions", anc, today, 92)
    fetch.fetch_index(start=ianc, end=today)
    bad = con.execute("SELECT source, ref, status FROM fetch_log WHERE status LIKE 'error%' AND "
                      "((source IN ('ann','ca') AND substr(ref, 12) >= ?) OR (source='ban' AND ref >= ?))",
                      (recent, recent)).fetchall()
    return [f"{s} {r}: {st}" for s, r, st in bad]


def build_ctx(cfg, asof=None, raw=None):
    """Audit context from the recent window (the live path). asof: use data up to this date only."""
    from auditor.data import derive, load_raw
    from auditor.run import Ctx
    raw = raw or load_raw(cfg, start=cfg["paper"]["history_start"], use_cache=False)
    return Ctx(cfg, X=derive(cfg, raw, asof)), raw


# ---------------------------------------------------------------- replay (backtest code)

def month_final(last_session, today):
    """Is the last session in the data the final session of its month? Yes once the run date is in a later month."""
    return (today.year, today.month) > (last_session.year, last_session.month)


def replay(ctx, over, start, today, provisional=False):
    """Run the book from its start through the latest session with audit.engine. provisional=True also treats the
    latest session as a decision day (heads-up on what the month-end orders would be)."""
    from auditor import engine, signals
    a = copy.deepcopy(ctx.a)
    a.update(over)
    cal = ctx.cal
    dec, S = ctx.S("monthly")
    i0 = int(cal.searchsorted(pd.Timestamp(start)))
    T = len(cal)
    if i0 >= T:
        return None
    last = T - 1
    final = month_final(cal[last].date(), today)
    days = [int(d) for d in dec if d >= i0 and (d < last or final or provisional)]
    sw = ctx.switch(a["switch"]["buffer"])
    plan = signals.make_plan(S, a, dec, ctx.sector, "A", None, sw, None, None)
    D = dict(ctx.base_D, EXIT_VETO=S["exit_veto"])
    r = engine.run(D, i0, T, plan, days, a, tax_on=True, stop_pct=a.get("stop_pct"), emit_pending=True)
    r.update({"i0": i0, "S": S, "dec": dec, "a": a, "switch": sw, "final": final})
    return r


def ranked_list(ctx, r, i, n=40):
    k = int(np.searchsorted(r["dec"], i))
    rk = r["S"]["rank"][k]
    order = np.argsort(np.nan_to_num(rk, nan=1e9), kind="stable")
    syms = ctx.X["syms"]
    return [syms[j] for j in order[:n] if rk[j] == rk[j]]


def decision_rows(ctx, r):
    syms = ctx.X["syms"]
    out = {}
    for i, sells, buys, held in r["decisions"]:
        out[ctx.cal[i].date().isoformat()] = {
            "sells": [syms[j] for j in sells], "buys": [syms[j] for j in buys], "held": [syms[j] for j in held],
            "ranked": ranked_list(ctx, r, i), "switch_on": int(bool(r["switch"][i]))}
    return out


# ---------------------------------------------------------------- record

def record(con, ctx, book, r, run_at):
    """Store decisions (first time seen), revisions, and the replay's current state. -> (new decisions, revisions)."""
    syms, cal = ctx.X["syms"], ctx.cal
    through = cal[-1].date().isoformat()
    new, revs = [], []
    for d, x in decision_rows(ctx, r).items():
        old = con.execute("SELECT sells, buys FROM decisions WHERE book=? AND date=?", (book, d)).fetchone()
        if old is None:
            con.execute("INSERT INTO decisions VALUES (?,?,?,?,?,?,?,?,?)",
                        (book, d, run_at, through, x["switch_on"], json.dumps(x["sells"]), json.dumps(x["buys"]),
                         json.dumps(x["held"]), json.dumps(x["ranked"])))
            new.append((d, x))
        elif (sorted(json.loads(old[0])), json.loads(old[1])) != (sorted(x["sells"]), x["buys"]):
            con.execute("INSERT INTO revisions VALUES (?,?,?,?,?)",
                        (run_at, book, d, json.dumps({"sells": json.loads(old[0]), "buys": json.loads(old[1])}),
                         json.dumps({"sells": x["sells"], "buys": x["buys"]})))
            revs.append((d, old, x))
    for t in ("equity", "holdings", "trades", "pending"):
        con.execute(f"DELETE FROM {t} WHERE book=?", (book,))
    i0 = r["i0"]
    con.executemany("INSERT INTO equity VALUES (?,?,?,?)",
                    [(book, cal[i0 + k].date().isoformat(), float(v), float(c))
                     for k, (v, c) in enumerate(zip(r["equity"], r["cash_share"]))])
    C, M = ctx.base_D["C"], ctx.X["M"]
    for j, p in r["open"].items():
        con.execute("INSERT INTO holdings VALUES (?,?,?,?,?,?,?)",
                    (book, syms[j], int(p["sh_raw"]), cal[p["bi"]].date().isoformat(), p["px_raw"], p["cost"],
                     float(p["sh"] * C[-1, j])))
    for t in r["trades"]:
        con.execute("INSERT INTO trades VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (book, syms[t["j"]], cal[t["entry_i"]].date().isoformat(), cal[t["exit_i"]].date().isoformat(),
                     int(t["shares_raw"]), t["entry_px_raw"], t["exit_px_raw"], t["pnl"], t["ret"], t["reason"]))
    for j, why in r["pending_sells"].items():
        con.execute("INSERT INTO pending VALUES (?,?,?,?,?)", (book, "sell", syms[j], why, through))
    for j in r["pending_buys"]:
        con.execute("INSERT INTO pending VALUES (?,?,?,?,?)", (book, "buy", syms[j], "", through))
    return new, revs


def bench_since(ctx, start):
    out = {}
    for nm, s in ctx.X["tri"].items():
        s = s.dropna()
        s0 = s[s.index >= pd.Timestamp(start)]
        if len(s0):
            out[nm] = float(s.iloc[-1] / s0.iloc[0] - 1)
    return out


def book_text(ctx, book, over, r, start, cap):
    syms, cal = ctx.X["syms"], ctx.cal
    v = r["equity"][-1]
    stop = f"-{over['stop_pct']:.0%} stop" if over.get("stop_pct") else "no stop"
    lines = [f"== {book}: {over['slots']} positions, rank > {over['hold_rank']} exit, {stop} ==",
             f"Value Rs {v:,.0f} ({v / cap - 1:+.1%} since {start})"]
    C = ctx.base_D["C"]
    for j, p in sorted(r["open"].items(), key=lambda x: syms[x[0]]):
        lines.append(f"  {syms[j]}: {int(p['sh_raw'])} sh since {cal[p['bi']].date()}, {C[-1, j] / p['px'] - 1:+.1%}")
    ps = [f"SELL {syms[j]} ({w})" for j, w in r["pending_sells"].items()]
    pb = [f"BUY {syms[j]}" for j in r["pending_buys"]]
    if ps or pb:
        lines.append("Orders for the next open: " + ", ".join(ps + pb))
    return "\n".join(lines)


def last_weekday_of_month(d):
    nxt = d + timedelta(days=1)
    while nxt.weekday() >= 5:
        nxt += timedelta(days=1)
    return nxt.month != d.month


# ---------------------------------------------------------------- jobs

def init(cfg, force=False, db=None):
    con = connect(cfg, db)
    if con.execute("SELECT COUNT(*) FROM books").fetchone()[0] and not force:
        print("Paper books already exist (python -m trader paper status). Use --force to restart them.")
        return
    for t in ("books", "decisions", "revisions", "equity", "holdings", "trades", "pending", "runs"):
        con.execute(f"DELETE FROM {t}")
    pc = cfg["paper"]
    now = datetime.now().isoformat(timespec="seconds")
    for name, over in pc["books"].items():
        con.execute("INSERT INTO books VALUES (?,?,?,?)", (name, json.dumps(over), pc["start"], now))
    con.commit()
    print(f"Paper books {', '.join(pc['books'])}: Rs {cfg['audit']['capital']:,.0f} each, first decision at the close of "
          f"the last session of the month containing {pc['start']} or later.")


def run(cfg, today=None, asof=None, notify=True, fetch=True, db=None, raw=None, quiet=False):
    from .paper import telegram
    pc = cfg["paper"]
    today = today or date.today()
    con = connect(cfg, db)
    books = con.execute("SELECT name, over, started FROM books").fetchall()
    if not books:
        raise SystemExit("No paper books - run: python -m trader paper init")
    problems = refresh_inputs(cfg, today) if fetch else []
    ctx, raw = build_ctx(cfg, asof, raw)
    cal = ctx.cal
    last = cal[-1].date()
    n_today = int(np.isfinite(ctx.X["C"][-1]).sum())
    alerts = [f"Input problem: {p}" for p in problems]
    if n_today < 300:
        alerts.append(f"Prices for {last} look incomplete ({n_today} stocks in the audit universe superset).")
    if (today - last).days > 4:
        alerts.append(f"Latest prices are from {last} - is the collector running?")
    run_at = datetime.now().isoformat(timespec="seconds") if asof is None else f"sim:{today}"
    msgs = []
    cap = cfg["audit"]["capital"]
    for name, over_j, start in books:
        over = json.loads(over_j)
        r = replay(ctx, over, start, today)
        if r is None:
            msgs.append(f"[{name}] waiting: the first decision is at the month-end close on/after {start}.")
            continue
        new, revs = record(con, ctx, name, r, run_at)
        for d, x in new:
            msgs.append(f"[{name}] month-end decision {d} (market switch {'ON' if x['switch_on'] else 'OFF - no buys'}): "
                        f"sell {', '.join(x['sells']) or '-'}; buy {', '.join(x['buys']) or '-'} at the next open")
        for d, old, x in revs:
            alerts.append(f"[{name}] decision {d} CHANGED on replay (data revised): was sells {old[0]} buys {old[1]}, "
                          f"now sells {x['sells']} buys {x['buys']}")
        fills = [t for t in r["trades"] if t["exit_i"] == len(cal) - 1] + \
                [p for p in r["open"].values() if p["bi"] == len(cal) - 1]
        if new or fills or revs:
            msgs.append(book_text(ctx, name, over, r, start, cap))
        if not r["final"] and last_weekday_of_month(last):
            rp = replay(ctx, over, start, today, provisional=True)
            syms = ctx.X["syms"]
            msgs.append(f"[{name}] PROVISIONAL (if {last} is the month's last session): "
                        f"sell {', '.join(syms[j] for j in rp['pending_sells']) or '-'}; "
                        f"buy {', '.join(syms[j] for j in rp['pending_buys']) or '-'}")
    con.execute("INSERT INTO runs VALUES (?,?,?)", (run_at, last.isoformat(), "; ".join(alerts)[:500]))
    con.commit()
    b = bench_since(ctx, books[0][2])
    text = "\n\n".join(alerts + msgs)
    if text and any(m for m in msgs if "waiting" not in m) or alerts:
        text = (f"PAPER TRADING (no real money) - data to {last}\n"
                + ", ".join(f"{k} {v:+.1%}" for k, v in b.items()) + " since start\n\n" + text)
        if not quiet:
            print(text)
        if notify:
            telegram(text)
    elif not quiet:
        print(f"{last}: nothing to report" + (f" ({msgs[0]})" if msgs else ""))
    return ctx, raw


def status(cfg, db=None):
    con = connect(cfg, db)
    for name, over, started in con.execute("SELECT name, over, started FROM books").fetchall():
        e = con.execute("SELECT date, value FROM equity WHERE book=? ORDER BY date DESC LIMIT 1", (name,)).fetchone()
        print(f"\n{name} {over}: start {started}" + (f"; {e[0]} value Rs {e[1]:,.0f}" if e else " (no data yet)"))
        for r in con.execute("SELECT symbol, shares, entry_date, entry_px, value FROM holdings WHERE book=?", (name,)):
            print(f"  holding {r[0]} {r[1]} sh since {r[2]} @ {r[3]:,.2f}, now Rs {r[4]:,.0f}")
        for r in con.execute("SELECT side, symbol, reason FROM pending WHERE book=?", (name,)):
            print(f"  pending {r[0]} {r[1]} {r[2]}")
        n = con.execute("SELECT COUNT(*), COALESCE(SUM(pnl), 0) FROM trades WHERE book=?", (name,)).fetchone()
        print(f"  closed trades {n[0]}, realised Rs {n[1]:,.0f}; decisions stored "
              f"{con.execute('SELECT COUNT(*) FROM decisions WHERE book=?', (name,)).fetchone()[0]}, revisions "
              f"{con.execute('SELECT COUNT(*) FROM revisions WHERE book=?', (name,)).fetchone()[0]}")


def parity(cfg, db=None, ctx=None, out=None):
    """Re-run the backtest (audit round-2 runner R2.run, full-history inputs when history.db is present) from each
    book's start and compare every stored paper decision: sells, buys (in order) and the top-40 ranking."""
    from auditor.round2 import R2
    from auditor.run import Ctx
    con = connect(cfg, db)
    if ctx is None:
        ctx = Ctx(cfg) if (ROOT / "data" / "history.db").exists() else build_ctx(cfg)[0]
    r2 = R2(ctx)
    rows = []
    for name, over_j, start in con.execute("SELECT name, over, started FROM books").fetchall():
        over = json.loads(over_j)
        bt = r2.run(start, None, over=over, tax_on=True)
        bt.update({"dec": ctx.S("monthly")[0], "S": ctx.S("monthly")[1], "switch": ctx.switch(ctx.a["switch"]["buffer"])})
        btd = decision_rows(ctx, bt)
        for d, sells, buys, ranked, through in con.execute(
                "SELECT date, sells, buys, ranked, data_through FROM decisions WHERE book=? ORDER BY date", (name,)):
            b = btd.get(d)
            row = {"book": name, "decision": d, "paper_data_through": through,
                   "paper_buys": " ".join(json.loads(buys)), "paper_sells": " ".join(json.loads(sells))}
            if b is None:
                row.update({"status": "not in backtest re-run (data ends earlier?)"})
            else:
                same = (sorted(json.loads(sells)) == sorted(b["sells"])) and json.loads(buys) == b["buys"]
                row.update({"backtest_buys": " ".join(b["buys"]), "backtest_sells": " ".join(b["sells"]),
                            "top40_same": json.loads(ranked) == b["ranked"], "status": "SAME" if same else "DIFFERENT"})
            rows.append(row)
    T = pd.DataFrame(rows)
    if out:
        T.to_csv(out, index=False)
    print(T.to_string(index=False) if len(T) else "no stored decisions yet")
    return T


def simulate(cfg, start, db, out=None):
    """PC check of the live path: the books start at `start`; for every later month-end the live code runs as the
    Pi would on the next session's evening (recent-window inputs, data cut at that session), then `parity`
    compares those decisions with the full-history backtest re-run."""
    from auditor.data import decision_dates
    if db.exists():
        db.unlink()
    c2 = copy.deepcopy(cfg)
    c2["paper"]["start"] = start
    init(c2, force=True, db=db)
    _, raw = build_ctx(c2)
    cal = raw["cal"]
    dec = [d for d in decision_dates(cal) if cal[d] >= pd.Timestamp(start)]
    raw_run = raw
    for d in dec:
        if d + 1 >= len(cal):
            continue
        nxt = cal[d + 1]
        print(f"-- simulated Pi run on {nxt.date()} (data to that session)", flush=True)
        run(c2, today=nxt.date(), asof=nxt, notify=False, fetch=False, db=db, raw=raw_run, quiet=True)
    run(c2, today=cal[-1].date(), asof=None, notify=False, fetch=False, db=db, raw=raw_run, quiet=True)
    return parity(c2, db=db, out=out)


def main(cfg, args):
    from . import paper as old
    if args.job == "chatid":
        return old.show_chat_ids()
    if args.job == "telegram":
        return old.setup_telegram()
    if args.job == "init":
        return init(cfg, force=args.force)
    if args.job == "status":
        return status(cfg)
    if args.job == "parity":
        return parity(cfg, out=ROOT / "data" / "paper_parity.csv")
    if args.job == "simulate":
        out = ROOT / "AUDIT" / "round3" / "results" / "paper_parity_simulated.csv"
        return simulate(cfg, args.start or "2026-05-29", ROOT / "data" / "paper_sim.db", out)
    try:
        run(cfg, notify=not args.quiet)
    except Exception as e:
        old.telegram(f"PAPER job failed {datetime.now():%Y-%m-%d %H:%M}: {type(e).__name__}: {str(e)[:300]}")
        raise
