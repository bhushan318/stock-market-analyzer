"""SQLite state (default ~/.sipwatch/sip.db on the Pi's boot drive, so it keeps working if the USB data disk drops out).
Holds public data (NAV, TRI) and the owner's private transactions: never committed, never sent anywhere."""

import json
import os
import sqlite3
from datetime import date, datetime

import pandas as pd

SCHEMA = """
CREATE TABLE IF NOT EXISTS nav (code INTEGER, date TEXT, nav REAL, PRIMARY KEY (code, date));
CREATE TABLE IF NOT EXISTS scheme (code INTEGER PRIMARY KEY, name TEXT, isin TEXT, first_seen TEXT, last_seen TEXT);
CREATE TABLE IF NOT EXISTS tri (name TEXT, date TEXT, value REAL, PRIMARY KEY (name, date));
CREATE TABLE IF NOT EXISTS txn (date TEXT, code INTEGER, isin TEXT, amount REAL, units REAL, nav REAL, kind TEXT,
                                source TEXT, fkey TEXT NOT NULL DEFAULT '', PRIMARY KEY (date, fkey, units, nav));
CREATE TABLE IF NOT EXISTS job (name TEXT PRIMARY KEY, last_ok TEXT, last_error TEXT, last_error_at TEXT);
CREATE TABLE IF NOT EXISTS alert (key TEXT PRIMARY KEY, kind TEXT, text TEXT, first_at TEXT, last_sent TEXT, resolved_at TEXT);
CREATE TABLE IF NOT EXISTS facts_seen (code INTEGER PRIMARY KEY, as_of TEXT, data TEXT);
"""


def connect(path):
    if path != ":memory:":
        os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    _migrate_txn(con)
    con.executescript(SCHEMA)
    if path != ":memory:":
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
    return con


def _fkey(code, isin):
    """Which fund a transaction belongs to: the AMFI code if known, else the ISIN (part of the unique key)."""
    return str(int(code)) if code else (isin or "")


def _migrate_txn(con):
    """2026-12-01: the txn key was (date, units, nav) - two funds bought on the same day with equal units and NAV
    collided and one was silently dropped. Rebuild with the fund in the key, keeping every existing row."""
    cols = [r[1] for r in con.execute("PRAGMA table_info(txn)")]
    if not cols or "fkey" in cols:
        return
    con.execute("ALTER TABLE txn RENAME TO txn_old")
    con.executescript(SCHEMA)
    for d, c, i, a, u, n, k, src in con.execute("SELECT date, code, isin, amount, units, nav, kind, source FROM txn_old").fetchall():
        con.execute("INSERT OR IGNORE INTO txn VALUES (?,?,?,?,?,?,?,?,?)", (d, c, i, a, u, n, k, src, _fkey(c, i)))
    con.execute("DROP TABLE txn_old")
    con.commit()


def now_s():
    return datetime.now().isoformat(timespec="seconds")


def save_nav(con, rows, codes=None):
    n = 0
    for r in rows:
        if codes and r["code"] not in codes:
            continue
        con.execute("INSERT OR REPLACE INTO nav VALUES (?,?,?)", (r["code"], r["date"], r["nav"]))
        con.execute("INSERT INTO scheme VALUES (?,?,?,?,?) ON CONFLICT(code) DO UPDATE SET last_seen=excluded.last_seen",
                    (r["code"], r["name"], r.get("isin"), r["date"], r["date"]))
        n += 1
    con.commit()
    return n


def save_tri(con, rows):
    con.executemany("INSERT OR REPLACE INTO tri VALUES (?,?,?)", rows)
    con.commit()
    return len(rows)


def nav_series(con, code):
    df = pd.read_sql("SELECT date, nav FROM nav WHERE code=? ORDER BY date", con, params=(code,))
    return pd.Series(df.nav.to_numpy(), index=pd.to_datetime(df.date), name=str(code))


def tri_series(con, name):
    df = pd.read_sql("SELECT date, value FROM tri WHERE name=? ORDER BY date", con, params=(name,))
    return pd.Series(df.value.to_numpy(), index=pd.to_datetime(df.date), name=name)


def last_date(con, table, key_col, key):
    r = con.execute(f"SELECT MAX(date) FROM {table} WHERE {key_col}=?", (key,)).fetchone()[0]
    return date.fromisoformat(r) if r else None


def scheme_name(con, code):
    r = con.execute("SELECT name FROM scheme WHERE code=?", (code,)).fetchone()
    return r[0] if r else None


def scheme_isin(con, code):
    r = con.execute("SELECT isin FROM scheme WHERE code=?", (code,)).fetchone()
    return r[0] if r else None


def add_txns(con, txns, code=None):
    n = 0
    for t in txns:
        c = t.get("code") or code
        cur = con.execute("INSERT OR IGNORE INTO txn VALUES (?,?,?,?,?,?,?,?,?)",
                          (t["date"], c, t.get("isin"), t["amount"], t["units"], t["nav"], t["kind"], t["source"],
                           _fkey(c, t.get("isin"))))
        n += cur.rowcount
    con.commit()
    return n


def txns(con, code=None, isin=None):
    q, p = "SELECT date, code, isin, amount, units, nav, kind, source FROM txn", []
    if code or isin:
        q += " WHERE code=? OR isin=?"
        p = [code, isin]
    cols = ["date", "code", "isin", "amount", "units", "nav", "kind", "source"]
    return [dict(zip(cols, r)) for r in con.execute(q + " ORDER BY date", p)]


def job_ok(con, name):
    con.execute("INSERT INTO job (name, last_ok) VALUES (?,?) ON CONFLICT(name) DO UPDATE SET last_ok=excluded.last_ok",
                (name, now_s()))
    con.commit()


def job_error(con, name, err):
    con.execute("INSERT INTO job (name, last_error, last_error_at) VALUES (?,?,?) ON CONFLICT(name) DO UPDATE SET "
                "last_error=excluded.last_error, last_error_at=excluded.last_error_at", (name, err[:300], now_s()))
    con.commit()


def job_last_ok(con, name):
    r = con.execute("SELECT last_ok FROM job WHERE name=?", (name,)).fetchone()
    return datetime.fromisoformat(r[0]) if r and r[0] else None


def facts_seen(con, code):
    r = con.execute("SELECT data FROM facts_seen WHERE code=?", (code,)).fetchone()
    return json.loads(r[0]) if r else None


def set_facts_seen(con, code, data):
    con.execute("INSERT OR REPLACE INTO facts_seen VALUES (?,?,?)", (code, data.get("as_of"), json.dumps(data, default=str)))
    con.commit()


def process_alerts(con, alerts, scope, repeat_hours, now=None):
    """Store alerts; return the ones to send now (new, re-opened, or open longer than repeat_hours[kind] since
    last sent). Open alerts whose key starts with one of the evaluated `scope` prefixes and that are absent now
    are marked resolved."""
    now = now or datetime.now()
    send, keys = [], set()
    for a in alerts:
        keys.add(a.key)
        r = con.execute("SELECT last_sent, resolved_at FROM alert WHERE key=?", (a.key,)).fetchone()
        due = r is None or r[1] is not None or \
            (now - datetime.fromisoformat(r[0])).total_seconds() > repeat_hours.get(a.kind, 24) * 3600
        if due:
            send.append(a)
            con.execute("INSERT INTO alert VALUES (?,?,?,?,?,NULL) ON CONFLICT(key) DO UPDATE SET text=excluded.text, "
                        "last_sent=excluded.last_sent, resolved_at=NULL", (a.key, a.kind, a.text, now.isoformat(timespec='seconds'),
                                                                           now.isoformat(timespec='seconds')))
    for key, kind in con.execute("SELECT key, kind FROM alert WHERE resolved_at IS NULL").fetchall():
        if key.startswith(tuple(scope)) and key not in keys:
            con.execute("UPDATE alert SET resolved_at=? WHERE key=?", (now.isoformat(timespec="seconds"), key))
    con.commit()
    return send


def open_alerts(con):
    return [r[0] for r in con.execute("SELECT text FROM alert WHERE resolved_at IS NULL ORDER BY first_at")]
