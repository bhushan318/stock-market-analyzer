"""Historical data for the audit -> data/audit.db (resumable; every request logged).

    python -m trader audit fetch deliv     # NSE MTO delivery files 2005-2019 (2020+ is in market.db)
    python -m trader audit fetch ban       # F&O ban lists 2006 ->
    python -m trader audit fetch deals     # bulk + block deals 2006 -> (monthly windows)
    python -m trader audit fetch ann       # all corporate announcements 2010 -> (weekly windows)
    python -m trader audit fetch ca        # corporate actions (dividends, splits, bonus) 2005 ->
    python -m trader audit fetch index     # niftyindices: Nifty 500 + Momentum 50 TRI, Nifty 500 price
    python -m trader audit fetch lists     # current Nifty 200 and Nifty200 Momentum 30 constituents
F&O OI history uses the existing `python -m trader fno fetch --start 2005-06-01` (data/fno.db).
All sources are public, no login. ~1 request/second per host.
"""

import csv
import io
import json
import sqlite3
import time
from datetime import date, datetime, timedelta

import requests

from .. import ROOT, nse
from ..collect import _weekdays

DB = ROOT / "data" / "audit.db"
SCHEMA = """
CREATE TABLE IF NOT EXISTS deliv (date TEXT, symbol TEXT, series TEXT, traded REAL, deliv REAL, deliv_pct REAL,
    PRIMARY KEY (date, symbol, series));
CREATE TABLE IF NOT EXISTS fo_ban (date TEXT, symbol TEXT, PRIMARY KEY (date, symbol));
CREATE TABLE IF NOT EXISTS deals_hist (date TEXT, kind TEXT, symbol TEXT, client TEXT, side TEXT, qty REAL, price REAL,
    remarks TEXT, PRIMARY KEY (date, kind, symbol, client, side, qty, price));
CREATE TABLE IF NOT EXISTS ann_hist (seq TEXT PRIMARY KEY, ts TEXT, symbol TEXT, category TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS corp_actions (symbol TEXT, ex_date TEXT, subject TEXT, series TEXT, face_val TEXT,
    PRIMARY KEY (symbol, ex_date, subject));
CREATE TABLE IF NOT EXISTS index_hist (name TEXT, date TEXT, close REAL, tri REAL, PRIMARY KEY (name, date));
CREATE TABLE IF NOT EXISTS lists (list TEXT, symbol TEXT, industry TEXT, fetched TEXT, PRIMARY KEY (list, symbol));
CREATE TABLE IF NOT EXISTS index_ohlc (name TEXT, date TEXT, open REAL, high REAL, low REAL, close REAL, PRIMARY KEY (name, date));
CREATE TABLE IF NOT EXISTS global_hist (ticker TEXT, date TEXT, open REAL, close REAL, PRIMARY KEY (ticker, date));
CREATE TABLE IF NOT EXISTS fetch_log (source TEXT, ref TEXT, status TEXT, rows INTEGER, at TEXT, PRIMARY KEY (source, ref));
"""


def connect():
    con = sqlite3.connect(DB, timeout=60)
    con.executescript(SCHEMA)
    return con


def _done(con, source):
    return {r[0] for r in con.execute("SELECT ref FROM fetch_log WHERE source=? AND status IN ('ok','missing')", (source,))}


def _log(con, source, ref, status, rows=0):
    con.execute("INSERT OR REPLACE INTO fetch_log VALUES (?,?,?,?,?)",
                (source, ref, status, rows, datetime.now().isoformat(timespec="seconds")))
    con.commit()


# ---------------------------------------------------------------- parsers (pure, tested)

def parse_mto(text, day):
    """MTO_DDMMYYYY.DAT -> rows. Record type 20: 20,sr,SYMBOL,SERIES,traded qty,deliverable qty,% deliv."""
    out = []
    for line in text.splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) >= 7 and p[0] == "20":
            try:
                out.append({"date": day, "symbol": p[2], "series": p[3], "traded": float(p[4]),
                            "deliv": float(p[5]), "deliv_pct": float(p[6])})
            except ValueError:
                continue
    return out


def parse_ban(text, day):
    out = []
    for line in text.splitlines()[1:]:
        p = [x.strip() for x in line.split(",")]
        if len(p) >= 2 and p[1]:
            out.append({"date": day, "symbol": p[1]})
    return out


def _d(s, fmt="%d-%b-%Y"):
    return datetime.strptime(s.strip().title(), fmt).date().isoformat()


def parse_deals_api(data, kind):
    out = []
    for x in data or []:
        try:
            out.append({"date": _d(x["BD_DT_DATE"]), "kind": kind, "symbol": (x.get("BD_SYMBOL") or "").strip(),
                        "client": (x.get("BD_CLIENT_NAME") or "").strip(), "side": (x.get("BD_BUY_SELL") or "").strip().upper(),
                        "qty": float(x.get("BD_QTY_TRD") or 0), "price": float(x.get("BD_TP_WATP") or 0),
                        "remarks": x.get("BD_REMARKS")})
        except (KeyError, ValueError):
            continue
    return out


def parse_ann_api(data):
    out = []
    for x in data or []:
        ts = x.get("an_dt") or x.get("sort_date")
        try:
            ts = datetime.strptime(ts, "%d-%b-%Y %H:%M:%S").isoformat()
        except (TypeError, ValueError):
            pass
        out.append({"seq": str(x.get("seq_id") or f"{x.get('symbol')}|{ts}|{hash(x.get('attchmntText'))}"), "ts": ts,
                    "symbol": (x.get("symbol") or "").strip(), "category": (x.get("desc") or "").strip(),
                    "text": (x.get("attchmntText") or "")[:2000]})
    return out


def parse_ca_api(data):
    out = []
    for x in data or []:
        try:
            out.append({"symbol": x["symbol"].strip(), "ex_date": _d(x["exDate"]), "subject": (x.get("subject") or "").strip(),
                        "series": x.get("series"), "face_val": x.get("faceVal")})
        except (KeyError, ValueError, AttributeError):
            continue
    return out


def _ins(con, table, rows):
    if not rows:
        return 0
    cols = list(rows[0])
    con.executemany(f"INSERT OR REPLACE INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                    [tuple(r[c] for c in cols) for r in rows])
    con.commit()
    return len(rows)


# ---------------------------------------------------------------- fetchers

def fetch_daily_files(source, url_fn, parse, table, start, end):
    con, client = connect(), nse.NSEClient()
    done = _done(con, source)
    days = [d for d in _weekdays(start, end) if d.isoformat() not in done]
    print(f"{source}: {len(days)} weekdays to fetch", flush=True)
    for k, d in enumerate(days):
        try:
            text = client.get(url_fn(d)).content.decode("latin1")
            n = _ins(con, table, parse(text, d.isoformat()))
            _log(con, source, d.isoformat(), "ok", n)
        except nse.NotPublished:
            _log(con, source, d.isoformat(), "missing")
        except Exception as e:  # noqa: BLE001 - logged, retried on the next run
            _log(con, source, d.isoformat(), f"error {type(e).__name__}")
        if k % 200 == 0:
            print(f"  {source} {d} ({k + 1}/{len(days)})", flush=True)


def _windows(start, end, days):
    d = start
    while d <= end:
        e = min(d + timedelta(days=days - 1), end)
        yield d, e
        d = e + timedelta(days=1)


def fetch_api(source, url_fn, parse, table, start, end, days, weekdays_only=False):
    con, client = connect(), nse.NSEClient()
    done = _done(con, source)
    wins = [(a, b) for a, b in _windows(start, end, days) if f"{a}|{b}" not in done
            and not (weekdays_only and a.weekday() >= 5)]
    print(f"{source}: {len(wins)} windows to fetch", flush=True)
    for k, (a, b) in enumerate(wins):
        ref = f"{a}|{b}"
        try:
            d = client.get(url_fn(a, b), api=True).json()
            d = d.get("data", d) if isinstance(d, dict) else d
            n = _ins(con, table, parse(d))
            _log(con, source, ref, "ok", n)
        except Exception as e:  # noqa: BLE001
            _log(con, source, ref, f"error {type(e).__name__}")
        if k % 25 == 0:
            print(f"  {source} {a} ({k + 1}/{len(wins)})", flush=True)


def _ddmmyyyy(d):
    return d.strftime("%d-%m-%Y")


# URL builders shared by the one-off history fetch and the daily live top-up (paper_live.refresh_inputs)
def url_ban(d):
    return f"{nse.ARCHIVE}/archives/fo/sec_ban/fo_secban_{d:%d%m%Y}.csv"


def url_ann(a, b):
    return f"{nse.WWW}/api/corporate-announcements?index=equities&from_date={_ddmmyyyy(a)}&to_date={_ddmmyyyy(b)}"


def url_ca(a, b):
    return f"{nse.WWW}/api/corporates-corporateActions?index=equities&from_date={_ddmmyyyy(a)}&to_date={_ddmmyyyy(b)}"


NIFTY = "https://www.niftyindices.com"


def _nifty_session():
    s = requests.Session()
    s.headers.update({"User-Agent": nse.UA, "Referer": f"{NIFTY}/reports/historical-data", "X-Requested-With": "XMLHttpRequest"})
    s.get(f"{NIFTY}/reports/historical-data", timeout=30)
    return s


def fetch_index(start=date(2005, 1, 1), end=None):
    end = end or date.today()
    con, s = connect(), _nifty_session()
    done = _done(con, "index")
    for name, kind in [("NIFTY 500", "tri"), ("NIFTY500 MOMENTUM 50", "tri"), ("NIFTY 500", "price"),
                       ("NIFTY200 MOMENTUM 30", "tri")]:
        for a, b in _windows(start, end, 360):
            ref = f"{name}|{kind}|{a}"
            if ref in done:
                continue
            j = "{'name':'%s','startDate':'%s','endDate':'%s','indexName':'%s'}" % (name, a.strftime("%d-%b-%Y"), b.strftime("%d-%b-%Y"), name)
            ep = "getTotalReturnIndexString" if kind == "tri" else "getHistoricaldatatabletoString"
            for t in range(3):
                try:
                    r = s.post(f"{NIFTY}/BackPage/{ep}", data=json.dumps({"cinfo": j}),
                               headers={"Content-Type": "application/json; charset=utf-8"}, timeout=40)
                    rows = json.loads(r.text)
                    break
                except Exception:  # noqa: BLE001
                    time.sleep(3 * (t + 1))
            else:
                _log(con, "index", ref, "error")
                continue
            out = []
            for x in rows:
                dt = datetime.strptime((x.get("Date") or x.get("HistoricalDate")).strip(), "%d %b %Y").date().isoformat()
                if kind == "tri":
                    out.append((name, dt, float(x["TotalReturnsIndex"])))
                else:
                    out.append((name, dt, float(x["CLOSE"])))
            col = "tri" if kind == "tri" else "close"
            for nm, dt, v in out:
                con.execute(f"INSERT INTO index_hist (name, date, {col}) VALUES (?,?,?) "
                            f"ON CONFLICT(name, date) DO UPDATE SET {col}=excluded.{col}", (nm, dt, v))
            con.commit()
            _log(con, "index", ref, "ok", len(out))
            time.sleep(1.0)
        print(f"  index {name} {kind} done", flush=True)


def fetch_index_ohlc(name="NIFTY 500", start=date(2005, 1, 1), end=None):
    """Daily open/high/low/close of an NSE index (niftyindices price history) -> index_ohlc (round 3, Q12)."""
    end = end or date.today()
    con, s = connect(), _nifty_session()
    done = _done(con, "index_ohlc")
    for a, b in _windows(start, end, 360):
        ref = f"{name}|{a}"
        if ref in done and b < end - timedelta(days=6):
            continue
        j = "{'name':'%s','startDate':'%s','endDate':'%s','indexName':'%s'}" % (name, a.strftime("%d-%b-%Y"), b.strftime("%d-%b-%Y"), name)
        for t in range(3):
            try:
                r = s.post(f"{NIFTY}/BackPage/getHistoricaldatatabletoString", data=json.dumps({"cinfo": j}),
                           headers={"Content-Type": "application/json; charset=utf-8"}, timeout=40)
                rows = json.loads(r.text)
                break
            except Exception:  # noqa: BLE001
                time.sleep(3 * (t + 1))
        else:
            _log(con, "index_ohlc", ref, "error")
            continue
        out = []
        for x in rows:
            dt = datetime.strptime(x["HistoricalDate"].strip(), "%d %b %Y").date().isoformat()
            f = lambda k: float(x[k]) if str(x.get(k, "")).replace(".", "", 1).replace("-", "", 1).isdigit() else None  # noqa: E731
            out.append((name, dt, f("OPEN"), f("HIGH"), f("LOW"), f("CLOSE")))
        con.executemany("INSERT OR REPLACE INTO index_ohlc VALUES (?,?,?,?,?,?)", out)
        con.commit()
        _log(con, "index_ohlc", ref, "ok", len(out))
        time.sleep(1.0)
    print(f"  index_ohlc {name} done", flush=True)


def fetch_global(tickers=("^GSPC", "^N225"), start="2005-01-01"):
    """Yahoo daily open/close of global indices -> global_hist (round 3, Q12). Free, no login."""
    import yfinance as yf
    con = connect()
    for tk in tickers:
        for t in range(3):
            try:
                df = yf.download(tk, start=start, progress=False, auto_adjust=False, threads=False)
                break
            except Exception:  # noqa: BLE001
                time.sleep(5 * (t + 1))
        else:
            print(f"  {tk} FAILED", flush=True)
            continue
        if hasattr(df.columns, "levels"):
            df.columns = df.columns.get_level_values(0)
        rows = [(tk, d.date().isoformat(), float(o), float(c)) for d, o, c in zip(df.index, df["Open"], df["Close"]) if c == c]
        con.executemany("INSERT OR REPLACE INTO global_hist VALUES (?,?,?,?)", rows)
        con.commit()
        print(f"  {tk}: {len(rows)} days {rows[0][1]} .. {rows[-1][1]}", flush=True)


def fetch_lists():
    con, s = connect(), _nifty_session()
    now = datetime.now().isoformat(timespec="seconds")
    for lst, url in [("nifty200", f"{NIFTY}/IndexConstituent/ind_nifty200list.csv"),
                     ("mom30", f"{NIFTY}/IndexConstituent/ind_nifty200Momentum30_list.csv")]:
        r = s.get(url, timeout=30)
        rows = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig", "replace"))))
        if not rows or "Symbol" not in rows[0]:
            print(lst, "FAILED", r.text[:200])
            continue
        con.execute("DELETE FROM lists WHERE list=?", (lst,))
        con.executemany("INSERT INTO lists VALUES (?,?,?,?)", [(lst, x["Symbol"].strip(), x.get("Industry"), now) for x in rows])
        con.commit()
        print(lst, len(rows))


def main(cfg, args):
    today = date.today()
    src = args.source
    if src == "deliv":
        fetch_daily_files("deliv", lambda d: f"{nse.ARCHIVE}/archives/equities/mto/MTO_{d:%d%m%Y}.DAT", parse_mto, "deliv",
                          date(2005, 1, 1), date(2019, 12, 31))
    elif src == "ban":
        fetch_daily_files("ban", url_ban, parse_ban, "fo_ban", date(2006, 1, 1), today)
    elif src in ("deals_bulk", "deals_block"):
        # the API returns at most 70 rows per request (monthly windows were truncated): one day per request
        kind = src.split("_")[1]
        fetch_api(f"{src}_daily", lambda a, b: f"{nse.WWW}/api/historicalOR/bulk-block-short-deals?optionType="
                  f"{kind}_deals&from={_ddmmyyyy(a)}&to={_ddmmyyyy(b)}", lambda d: parse_deals_api(d, kind), "deals_hist",
                  date(2005, 1, 1), today, 1, weekdays_only=True)
    elif src == "deals":
        for kind in ("bulk", "block"):
            fetch_api(f"deals_{kind}", lambda a, b, k=kind: f"{nse.WWW}/api/historicalOR/bulk-block-short-deals?optionType="
                      f"{k}_deals&from={_ddmmyyyy(a)}&to={_ddmmyyyy(b)}", lambda d, k=kind: parse_deals_api(d, k), "deals_hist",
                      date(2005, 1, 1), today, 31)
    elif src == "ann":
        fetch_api("ann", url_ann, parse_ann_api, "ann_hist", date(2008, 1, 1), today, 3)
    elif src == "ca":
        fetch_api("ca", url_ca, parse_ca_api, "corp_actions", date(2005, 1, 1), today, 92)
    elif src == "index":
        fetch_index()
    elif src == "lists":
        fetch_lists()
    elif src == "index_ohlc":
        fetch_index_ohlc()
    elif src == "global":
        fetch_global()
