"""Morning brief on Telegram, 08:00 IST on NSE trading days (deploy/trader-brief.timer).

    python -m trader.brief            build and send (skips weekends and config brief.holidays)
    python -m trader.brief --print    build and print only (any day)

Numbers come only from data; Claude is used only to pick and label headlines (news section). Sections:
  overnight  - S&P 500 last session and what that has meant for the Indian opening gap (PROGRESS.md study 16),
               USD/INR, Brent, gold, US 10y (Yahoo, fetched at run time)
  India      - Nifty 50 / Nifty 500 / India VIX last close, FII/DII net (data/market.db fii_dii)
  paper      - each paper book: value, last day, since start, orders queued for today's open
  holdings   - last day's announcements and bulk/block deals in stocks the paper books hold
  news       - up to 8 market-moving headlines from the last 16 h (trader/headlines.py: Claude picks and labels,
               original headline text printed; keyword fallback)
  SIP        - days to the next instalment
  data       - last bhavcopy date (stale data warning)
Market data is public; nothing about the owner's accounts is used or sent.
"""

import argparse
import datetime as dt
import sqlite3
from pathlib import Path

import yaml

from . import extra, headlines

ROOT = Path(__file__).resolve().parent.parent
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))

# PROGRESS.md study 16 (2006-2026, avg top-200 stock): S&P 500 last night -> Indian opening gap, open -> close
GAP_TABLE = [(-99.0, -2.0, "falls more than 2%", -1.22, +0.28), (-2.0, -1.0, "falls 1-2%", -0.31, -0.15),
             (-1.0, 1.0, "is within +/-1%", +0.23, -0.12), (1.0, 2.0, "rises 1-2%", +0.67, -0.24),
             (2.0, 99.0, "rises more than 2%", +1.26, -0.43)]

OVERNIGHT = [("^GSPC", "S&P 500"), ("INR=X", "USD/INR"), ("BZ=F", "Brent"), ("GC=F", "Gold"), ("^TNX", "US 10y yield")]
INDIA = [("^NSEI", "Nifty 50"), ("^CRSLDX", "Nifty 500"), ("^INDIAVIX", "India VIX")]


def is_trading_day(day, holidays=()):
    return day.weekday() < 5 and day.isoformat() not in {str(h) for h in holidays}


def gap_reading(spx_pct):
    """S&P 500 % move last night -> one line from the study (an opening-gap reading, not a trade signal)."""
    for lo, hi, label, gap, oc in GAP_TABLE:
        if lo <= spx_pct < hi:
            return (f"History when the S&P {label}: Indian stocks opened {gap:+.2f}% on average, then "
                    f"{oc:+.2f}% open->close. It's in the opening price already - no edge after costs.")
    return ""


def last_change(closes):
    """[(date, close)] oldest->newest -> (date, close, % change vs previous close) or None."""
    pts = [(d, c) for d, c in closes if c == c and c is not None]   # drop NaN
    if len(pts) < 2:
        return None
    (_, prev), (d, last) = pts[-2], pts[-1]
    return d, last, (last / prev - 1) * 100


def fetch_closes(tickers, days=10):
    """{ticker: [(date, close)]} from Yahoo; missing tickers are left out (the brief says so)."""
    import yfinance as yf
    out = {}
    try:
        df = yf.download(tickers, period=f"{days}d", interval="1d", progress=False, auto_adjust=False,
                         group_by="ticker", threads=False, timeout=20)
    except Exception:  # noqa: BLE001 - a brief without prices is still worth sending
        return out
    for t in tickers:
        try:
            s = df[t]["Close"].dropna()
            out[t] = [(i.date(), float(v)) for i, v in s.items()]
        except Exception:  # noqa: BLE001
            continue
    return out


def fmt_line(name, ch, prev_close=None):
    """'S&P 500 6,931.14 (+0.5%, 16 Dec)'; yields (prev_close given) show the change in basis points."""
    if not ch:
        return f"{name}: n/a"
    d, last, pct = ch
    if prev_close is not None:
        return f"{name} {last:.2f}% ({(last - prev_close) * 100:+.0f} bp, {d:%d %b})"
    return f"{name} {last:,.2f} ({pct:+.1f}%, {d:%d %b})"


def section_markets(closes):
    lines = ["OVERNIGHT"]
    spx = last_change(closes.get("^GSPC", []))
    for t, name in OVERNIGHT:
        ch = last_change(closes.get(t, []))
        prev = ch[1] / (1 + ch[2] / 100) if ch and t == "^TNX" else None
        lines.append("  " + fmt_line(name, ch, prev))
    if spx:
        lines.append("  " + gap_reading(spx[2]))
    lines.append("INDIA (last close)")
    for t, name in INDIA:
        lines.append("  " + fmt_line(name, last_change(closes.get(t, []))))
    return lines


def section_flows(con):
    rows = con.execute("SELECT date, category, net FROM fii_dii WHERE date = (SELECT MAX(date) FROM fii_dii)").fetchall()
    if not rows:
        return []
    d = rows[0][0]
    parts = [f"{c.split('/')[0]} {n:+,.0f} cr" for _, c, n in sorted(rows, key=lambda r: r[1], reverse=True)]
    return [f"  Flows {d}: " + ", ".join(parts)]


def section_paper(pcon):
    lines, held = ["PAPER BOOKS (no real money)"], set()
    for name, started in pcon.execute("SELECT name, started FROM books ORDER BY name").fetchall():
        eq = pcon.execute("SELECT date, value FROM equity WHERE book=? ORDER BY date DESC LIMIT 2", (name,)).fetchall()
        first = pcon.execute("SELECT value FROM equity WHERE book=? ORDER BY date LIMIT 1", (name,)).fetchone()
        if not eq:
            continue
        day = f", day {eq[0][1] / eq[1][1] - 1:+.1%}" if len(eq) > 1 else ""
        since = f", {eq[0][1] / first[0] - 1:+.1%} since {started}" if first else ""
        lines.append(f"  {name}: Rs {eq[0][1]:,.0f}{day}{since}")
        for side, sym, reason in pcon.execute("SELECT side, symbol, reason FROM pending WHERE book=?", (name,)):
            lines.append(f"    at today's open: {side} {sym} ({reason})")
        held |= {r[0] for r in pcon.execute("SELECT symbol FROM holdings WHERE book=?", (name,))}
    return lines, held


def section_holdings_news(con, held, since):
    if not held:
        return []
    q = ",".join("?" * len(held))
    ann = con.execute(f"SELECT symbol, subject FROM announcements WHERE symbol IN ({q}) AND fetched_at >= ? "
                      f"ORDER BY published", (*sorted(held), since)).fetchall()
    deals = con.execute(f"SELECT date, kind, symbol, side, qty, price FROM deals WHERE symbol IN ({q}) AND date >= ? "
                        f"ORDER BY date", (*sorted(held), since[:10])).fetchall()
    if not ann and not deals:
        return ["HELD STOCKS: no announcements or bulk/block deals since yesterday"]
    lines = ["HELD STOCKS"]
    lines += [f"  {s}: {(subj or '')[:90]}" for s, subj in ann[:8]]
    if len(ann) > 8:
        lines.append(f"  (+{len(ann) - 8} more announcements)")
    lines += [f"  {s}: {k} deal {side} {q_:,} @ {p:,.2f} ({d})" for d, k, s, side, q_, p in deals[:6]]
    return lines


def next_instalment(today, sip):
    inst = (sip or {}).get("instalment") or {}
    if not inst.get("day"):
        return None
    start = dt.date.fromisoformat(str(inst.get("start", today.isoformat())))
    d = max(today, start)
    cand = d.replace(day=inst["day"]) if d.day <= inst["day"] else (d.replace(day=1) + dt.timedelta(days=32)).replace(day=inst["day"])
    cand = max(cand, start)
    return cand, (cand - today).days, inst.get("amount")


def section_data(con, today):
    last = con.execute("SELECT MAX(date) FROM eq_daily").fetchone()[0]
    if not last:
        return ["DATA: no prices in market.db!"]
    prev = today - dt.timedelta(days=1)
    while prev.weekday() >= 5:
        prev -= dt.timedelta(days=1)
    ok = last >= prev.isoformat()
    return [f"DATA: prices to {last}" + ("" if ok else f" - expected {prev}: check the collectors (/status)")]


def build(cfg, today=None, closes=None, refresh_news=True):
    today = today or dt.datetime.now(IST).date()
    since = (today - dt.timedelta(days=1 if today.weekday() else 3)).isoformat()   # Monday: since Friday
    lines = [f"Morning brief {today:%a %d %b %Y}"]
    lines += section_markets(closes if closes is not None else fetch_closes([t for t, _ in OVERNIGHT + INDIA]))
    if refresh_news:
        try:   # fresh headlines right before the brief (same collector as the hourly job)
            wcon = sqlite3.connect(ROOT / "data/market.db", timeout=120)
            extra.collect_news_feeds(wcon)
            wcon.commit()
            wcon.close()
        except Exception:  # noqa: BLE001 - the hourly job's headlines are still there
            pass
    con = sqlite3.connect(f"file:{ROOT / 'data/market.db'}?mode=ro", uri=True, timeout=60)
    try:
        lines += section_flows(con)
        held = set()
        pdb = ROOT / cfg.get("paper", {}).get("db", "data/paper_live.db")
        if pdb.exists():
            pcon = sqlite3.connect(f"file:{pdb}?mode=ro", uri=True, timeout=60)
            try:
                pl, held = section_paper(pcon)
                lines += pl
            finally:
                pcon.close()
        lines += section_holdings_news(con, held, since)
        lines += headlines.section(con)
        nxt = next_instalment(today, cfg.get("sip"))
        if nxt:
            lines.append(f"SIP: next instalment {nxt[0]:%a %d %b}" + (f" (in {nxt[1]} days)" if nxt[1] else " - TODAY")
                         + (f", Rs {nxt[2]:,}" if nxt[2] else ""))
        lines += section_data(con, today)
    finally:
        con.close()
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m trader.brief")
    ap.add_argument("--print", action="store_true", help="print only, any day")
    a = ap.parse_args(argv)
    cfg = yaml.safe_load(open(ROOT / "config.yaml", encoding="utf-8"))
    today = dt.datetime.now(IST).date()
    if not a.print and not is_trading_day(today, (cfg.get("brief") or {}).get("holidays") or []):
        print(f"{today}: not a trading day, no brief")
        return
    text = build(cfg, today)
    if a.print:
        print(text)
        return
    from .paper import telegram
    telegram(text)


if __name__ == "__main__":
    main()
