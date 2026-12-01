"""Live execution for the final-configuration book via Zerodha Kite Connect (Personal, free plan). DRY-RUN by default.

    python -m trader exec run        # daily, after the paper run: fills, reconciliation, plan, retries, heartbeat
    python -m trader exec listen     # long-running Telegram listener: /approve /reject /stop /resume /status /login
    python -m trader exec status
    python -m trader exec kite-check # read-only Kite test (profile, funds, holdings) - needs a login token

REAL ORDERS ARE LOCKED. They are sent only if config exec.mode == "live" AND .env has EXEC_LIVE=I_ACCEPT_REAL_ORDERS.
Otherwise the simulated broker (DryRunBroker) "places" orders: they are logged, and filled against the next session's
bhavcopy (buy limit fills if the day's low reaches it, at min(open, limit); sell if the high reaches it).

What Kite is used for: orders, order book, holdings/positions, funds. NOTHING depends on Kite market data (the free
plan has none): signals, previous closes and limit prices come from our NSE end-of-day pipeline (paper_live.build_ctx).
Planning: the same engine as the backtest and the paper book, run for one session from the bot's real book
(engine.run(init=...)): daily veto exits + on the month's last session the rank sells and buys for free slots.
Orders: CNC, LIMIT, DAY (AMO when placed outside market hours). Buy limit = previous close x (1 + 0.5%) rounded down to
the tick; sell limit = previous close x (1 - 0.5%) rounded up. At most `max_orders_per_day` per trading day (sells
first), at most `max_order_value` each, total buys never above available cash (the rest waits a day). Every order has a
unique tag (MO + decision yymmdd + item + side + attempt); before placing, the broker's order book is checked for the
tag, so a restart never duplicates an order. Unfilled / partly filled / circuit-blocked orders are retried on the next
trading day for the remaining quantity (buys for at most `max_buy_retry_days` days), each retry logged.
Reconciliation daily: broker holdings and cash vs the bot's book; any mismatch halts all trading and alerts.
Login: the owner logs in on Zerodha's own page (2FA) from the link the bot sends, then pastes the address Zerodha
redirects to; the bot exchanges the request token for the day's access token (data/kite_token.json, owner-only file).
No credentials are stored or typed by the bot. Secrets (.env KITE_API_KEY, KITE_API_SECRET, TELEGRAM_*) are never
printed or logged.
"""

import copy
import hashlib
import json
import math
import os
import sqlite3
import time
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
import requests

from . import ROOT

LIVE_PHRASE = "I_ACCEPT_REAL_ORDERS"
TERMINAL = {"COMPLETE", "CANCELLED", "REJECTED"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS control (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS book (symbol TEXT PRIMARY KEY, qty INTEGER, cost REAL, first_buy TEXT);
CREATE TABLE IF NOT EXISTS plans (plan_id TEXT PRIMARY KEY, decision TEXT, kind TEXT, created TEXT, status TEXT,
    approved_at TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS orders (tag TEXT PRIMARY KEY, plan_id TEXT, item INTEGER, symbol TEXT, side TEXT, qty INTEGER,
    limit_px REAL, value REAL, reason TEXT, attempt INTEGER, trade_day TEXT, status TEXT, broker_id TEXT,
    filled_qty INTEGER DEFAULT 0, avg_px REAL, applied_qty INTEGER DEFAULT 0, note TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS events (at TEXT, kind TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS dry_orders (broker_id TEXT PRIMARY KEY, tag TEXT, symbol TEXT, side TEXT, qty INTEGER,
    price REAL, trade_day TEXT, status TEXT, filled INTEGER DEFAULT 0, avg REAL);
CREATE TABLE IF NOT EXISTS dry_account (symbol TEXT PRIMARY KEY, qty INTEGER);
CREATE TABLE IF NOT EXISTS holidays (date TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS paper_compare (decision TEXT, symbol TEXT, side TEXT, paper_qty INTEGER, paper_px REAL,
    exec_qty INTEGER, exec_limit REAL, exec_filled INTEGER, exec_px REAL, note TEXT, PRIMARY KEY (decision, symbol, side));
"""


def now():
    return datetime.now().isoformat(timespec="seconds")


def live_unlocked(cfg, env=None):
    env = env if env is not None else _env()
    return cfg["exec"]["mode"] == "live" and env.get("EXEC_LIVE") == LIVE_PHRASE


def _env():
    from .paper import load_env
    e = load_env()
    path = ROOT / ".env"
    if path.exists():
        for line in open(path, encoding="utf-8"):
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.strip().split("=", 1)
                e.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    return {**e, **{k: v for k, v in os.environ.items() if k.startswith(("KITE_", "EXEC_", "TELEGRAM_"))}}


def tick_round(px, tick, up):
    n = px / tick
    n = math.ceil(n - 1e-9) if up else math.floor(n + 1e-9)
    return round(n * tick, 2)


def make_tag(decision, item, side, attempt):
    """Kite tag (<= 20 alphanumeric chars), unique per order attempt: MO + yymmdd + item + B/S + attempt (1-9, A-Z)."""
    d = pd.Timestamp(decision)
    a = "123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"[min(attempt, 35) - 1]
    return f"MO{d:%y%m%d}{item:02d}{side[0].upper()}{a}"


def reconcile(book, book_cash, broker_pos, broker_cash, dedicated, tol):
    """-> list of mismatch descriptions (pure; tested). book / broker_pos: {symbol: qty}."""
    out = []
    for s in sorted(set(book) | (set(broker_pos) if dedicated else set())):
        b, k = int(book.get(s, 0)), int(broker_pos.get(s, 0))
        if b != k:
            out.append(f"{s}: book {b} vs broker {k}")
    if broker_cash is not None:
        if dedicated and abs(broker_cash - book_cash) > tol:
            out.append(f"cash: book Rs {book_cash:,.0f} vs broker Rs {broker_cash:,.0f}")
        if not dedicated and broker_cash < book_cash - tol:
            out.append(f"cash: broker Rs {broker_cash:,.0f} below the book's Rs {book_cash:,.0f}")
    return out


def size_orders(sells, buys, book, cash, prev_close, ec):
    """Planned sells {symbol: reason} and buys [symbol, best first] -> order items (pure; tested).
    Buy value = min(book equity / slots, max_order_value); quantity leaves room for charges like the engine."""
    eq = cash + sum(q * prev_close.get(s, 0.0) for s, q in book.items())
    slot = eq / ec["slots"]
    items = []
    for s, why in sells.items():
        if book.get(s, 0) > 0 and s in prev_close:
            lim = tick_round(prev_close[s] * (1 - ec["sell_limit_below_close"]), ec["tick"], up=True)
            items.append({"symbol": s, "side": "SELL", "qty": int(book[s]), "limit": lim, "reason": why})
    for s in buys:
        if s not in prev_close:
            continue
        lim = tick_round(prev_close[s] * (1 + ec["buy_limit_above_close"]), ec["tick"], up=False)
        q = int(math.floor(min(slot, ec["max_order_value"]) / (lim * 1.0013)))
        if q >= 1:
            items.append({"symbol": s, "side": "BUY", "qty": q, "limit": lim, "reason": "momentum rank (new slot)"})
    for it in items:
        it["value"] = round(it["qty"] * it["limit"], 2)
    return items


# ---------------------------------------------------------------- brokers

class KiteREST:
    """Minimal Kite Connect v3 REST client (orders, portfolio, funds). No market-data endpoints are used."""
    ROOT = "https://api.kite.trade"

    def __init__(self, api_key, access_token, timeout=15, retries=3):
        self.h = {"X-Kite-Version": "3", "Authorization": f"token {api_key}:{access_token}"}
        self.timeout, self.retries = timeout, retries

    def _req(self, method, path, data=None):
        err = None
        for k in range(self.retries):
            try:
                r = requests.request(method, self.ROOT + path, headers=self.h, data=data, timeout=self.timeout)
                if r.status_code in (429, 502, 503, 504):
                    raise requests.HTTPError(f"HTTP {r.status_code}")
                j = r.json()
                if j.get("status") != "success":
                    raise RuntimeError(f"Kite {j.get('error_type', 'error')}: {str(j.get('message', ''))[:200]}")
                return j["data"]
            except (requests.ConnectionError, requests.Timeout, requests.HTTPError) as e:
                err = e
                time.sleep(2 * 2 ** k)
        raise RuntimeError(f"Kite request failed after {self.retries} tries: {type(err).__name__}")

    @staticmethod
    def session(api_key, request_token, api_secret):
        cs = hashlib.sha256((api_key + request_token + api_secret).encode()).hexdigest()
        r = requests.post(KiteREST.ROOT + "/session/token", headers={"X-Kite-Version": "3"},
                          data={"api_key": api_key, "request_token": request_token, "checksum": cs}, timeout=20)
        j = r.json()
        if j.get("status") != "success":
            raise RuntimeError(f"Kite login exchange failed: {j.get('error_type', '')}")
        return j["data"]["access_token"]

    def profile(self):
        return self._req("GET", "/user/profile")

    def margins(self):
        return self._req("GET", "/user/margins/equity")

    def holdings(self):
        return self._req("GET", "/portfolio/holdings")

    def positions(self):
        return self._req("GET", "/portfolio/positions")

    def orders(self):
        return self._req("GET", "/orders")

    def place(self, variety, params):
        return self._req("POST", f"/orders/{variety}", params)["order_id"]

    def cancel(self, variety, order_id):
        return self._req("DELETE", f"/orders/{variety}/{order_id}")


class KiteBroker:
    """Broker interface over Kite. place() refuses unless live mode is unlocked (double lock)."""

    def __init__(self, cfg, env=None, rest=None):
        self.cfg, self.env = cfg, env if env is not None else _env()
        self.rest = rest
        if rest is None:
            tok = load_token()
            if tok and self.env.get("KITE_API_KEY"):
                self.rest = KiteREST(self.env["KITE_API_KEY"], tok)

    def token_ok(self):
        if self.rest is None:
            return False
        try:
            self.rest.profile()
            return True
        except Exception:  # noqa: BLE001 - expired/invalid token -> ask the owner to log in
            return False

    def holdings(self):
        out = {}
        for h in self.rest.holdings():
            out[h["tradingsymbol"]] = out.get(h["tradingsymbol"], 0) + int(h.get("quantity", 0)) + int(h.get("t1_quantity", 0))
        for p in self.rest.positions().get("day", []):  # today's CNC buys/sells not yet in holdings
            if p.get("product") == "CNC" and p.get("exchange") == "NSE":
                out[p["tradingsymbol"]] = out.get(p["tradingsymbol"], 0) + int(p.get("quantity", 0))
        return {s: q for s, q in out.items() if q}

    def cash(self):
        return float(self.rest.margins()["net"])

    def orders(self):
        return [{"tag": o.get("tag"), "broker_id": o["order_id"], "status": o["status"], "symbol": o["tradingsymbol"],
                 "filled": int(o.get("filled_quantity") or 0), "avg": float(o.get("average_price") or 0.0),
                 "qty": int(o.get("quantity") or 0), "msg": o.get("status_message")} for o in self.rest.orders()]

    def place(self, symbol, side, qty, price, tag, amo):
        if not live_unlocked(self.cfg, self.env):
            raise PermissionError("live orders are locked (exec.mode != live or EXEC_LIVE not confirmed)")
        return self.rest.place("amo" if amo else "regular", {
            "tradingsymbol": symbol, "exchange": "NSE", "transaction_type": side, "order_type": "LIMIT",
            "quantity": int(qty), "price": price, "product": "CNC", "validity": "DAY", "tag": tag})

    def cancel(self, broker_id, amo=False):
        return self.rest.cancel("amo" if amo else "regular", broker_id)


class DryRunBroker:
    """Simulated broker: logs 'placed' orders and fills them against the trade day's bhavcopy (bars(symbol, day))."""

    def __init__(self, con, capital, bars=None, costs=None):
        self.con, self.bars, self.costs = con, bars, costs
        if self.con.execute("SELECT value FROM control WHERE key='dry_cash'").fetchone() is None:
            self.con.execute("INSERT INTO control VALUES ('dry_cash', ?)", (str(capital),))

    def token_ok(self):
        return True

    def _cash(self):
        return float(self.con.execute("SELECT value FROM control WHERE key='dry_cash'").fetchone()[0])

    def holdings(self):
        return {s: q for s, q in self.con.execute("SELECT symbol, qty FROM dry_account WHERE qty != 0")}

    def cash(self):
        return self._cash()

    def resolve(self):
        from .costs import buy_charges, sell_charges
        for bid, sym, side, qty, px, day in self.con.execute(
                "SELECT broker_id, symbol, side, qty, price, trade_day FROM dry_orders WHERE status='OPEN'").fetchall():
            bar = self.bars(sym, day) if self.bars else None
            if bar is None:
                continue
            o, h, l_ = bar
            fill = (l_ <= px) if side == "BUY" else (h >= px)
            if not fill or not (o == o):
                self.con.execute("UPDATE dry_orders SET status='CANCELLED' WHERE broker_id=?", (bid,))
                continue
            avg = min(o, px) if side == "BUY" else max(o, px)
            v = qty * avg
            cash = self._cash() + (-(v + buy_charges(v, self.costs)) if side == "BUY" else v - sell_charges(v, self.costs))
            self.con.execute("UPDATE control SET value=? WHERE key='dry_cash'", (str(cash),))
            self.con.execute("INSERT INTO dry_account VALUES (?, ?) ON CONFLICT(symbol) DO UPDATE SET qty = qty + ?",
                             (sym, qty if side == "BUY" else -qty, qty if side == "BUY" else -qty))
            self.con.execute("UPDATE dry_orders SET status='COMPLETE', filled=?, avg=? WHERE broker_id=?", (qty, avg, bid))

    def orders(self):
        self.resolve()
        return [{"tag": t, "broker_id": b, "status": st, "symbol": s, "filled": f, "avg": a or 0.0, "qty": q, "msg": "dry-run"}
                for b, t, s, st, f, a, q in self.con.execute(
                    "SELECT broker_id, tag, symbol, status, filled, avg, qty FROM dry_orders")]

    def place(self, symbol, side, qty, price, tag, amo, trade_day=None):
        bid = f"DRY{tag}"
        self.con.execute("INSERT OR IGNORE INTO dry_orders VALUES (?,?,?,?,?,?,?,'OPEN',0,NULL)",
                         (bid, tag, symbol, side, qty, price, trade_day))
        print(f"DRY-RUN (not sent): {side} {qty} {symbol} LIMIT {price} CNC tag {tag}", flush=True)
        return bid

    def cancel(self, broker_id, amo=False):
        self.con.execute("UPDATE dry_orders SET status='CANCELLED' WHERE broker_id=? AND status='OPEN'", (broker_id,))


# ---------------------------------------------------------------- token

def token_path():
    return ROOT / "data" / "kite_token.json"


def load_token():
    p = token_path()
    if not p.exists():
        return None
    d = json.load(open(p))
    # Kite access tokens expire at ~06:00 IST the next day
    saved = datetime.fromisoformat(d["saved_at"])
    expiry = datetime.combine(saved.date() + timedelta(days=1 if saved.hour >= 6 else 0), datetime.min.time()) + timedelta(hours=6)
    return d["access_token"] if datetime.now() < expiry else None


def save_token(tok):
    p = token_path()
    with open(p, "w") as fh:
        json.dump({"access_token": tok, "saved_at": now()}, fh)
    try:
        os.chmod(p, 0o600)
    except OSError:
        pass


def login_url(env):
    return f"https://kite.zerodha.com/connect/login?v=3&api_key={env.get('KITE_API_KEY', '')}"


# ---------------------------------------------------------------- executor

class Executor:
    def __init__(self, cfg, broker=None, notify=None, db=None, con=None):
        self.cfg, self.ec = cfg, cfg["exec"]
        self.con = con or sqlite3.connect(db or ROOT / self.ec["db"], timeout=60)
        self.con.executescript(SCHEMA)
        self.notify = notify or (lambda text: print(text))
        self.live = live_unlocked(cfg)
        if self.con.execute("SELECT value FROM control WHERE key='cash'").fetchone() is None:
            self.con.execute("INSERT INTO control VALUES ('cash', ?)", (str(self.ec["capital"]),))
        self.broker = broker
        self.con.commit()

    # --- state
    def get(self, k, default=None):
        r = self.con.execute("SELECT value FROM control WHERE key=?", (k,)).fetchone()
        return r[0] if r else default

    def set(self, k, v):
        self.con.execute("INSERT INTO control VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (k, str(v)))
        self.con.commit()

    def log(self, kind, text):
        self.con.execute("INSERT INTO events VALUES (?,?,?)", (now(), kind, text))
        self.con.commit()
        print(f"[{kind}] {text}", flush=True)

    def halted(self):
        return self.get("halted", "0") == "1"

    def halt(self, why):
        self.set("halted", "1")
        self.set("halt_reason", why)
        self.log("halt", why)

    def book(self):
        return {s: q for s, q in self.con.execute("SELECT symbol, qty FROM book WHERE qty != 0")}

    def cash(self):
        return float(self.get("cash"))

    # --- plans
    def create_plan(self, plan_id, decision, kind, items, trade_day):
        if self.con.execute("SELECT 1 FROM plans WHERE plan_id=?", (plan_id,)).fetchone():
            return False
        self.con.execute("INSERT INTO plans VALUES (?,?,?,?,?,?,?)", (plan_id, decision, kind, now(), "proposed", None, ""))
        for k, it in enumerate(items, 1):
            self.con.execute("INSERT INTO orders (tag, plan_id, item, symbol, side, qty, limit_px, value, reason, attempt, "
                             "trade_day, status, created) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                             (make_tag(decision, k, it["side"], 1), plan_id, k, it["symbol"], it["side"], it["qty"],
                              it["limit"], it["value"], it["reason"], 1, trade_day, "proposed", now()))
        self.con.commit()
        mode = "LIVE" if self.live else "DRY-RUN"
        lines = [f"[{mode}] Plan {plan_id} for {trade_day} (decision {decision}, {kind}):"]
        for it in items:
            lines.append(f"  {it['side']} {it['symbol']} x{it['qty']} limit Rs {it['limit']:,.2f} = Rs {it['value']:,.0f} ({it['reason']})")
        lines.append(f"Approve: /approve {plan_id}    Reject: /reject {plan_id}")
        self.notify("\n".join(lines))
        self.log("plan", f"{plan_id}: {len(items)} orders proposed")
        return True

    def approve(self, plan_id, place=True):
        r = self.con.execute("SELECT status FROM plans WHERE plan_id=?", (plan_id,)).fetchone()
        if r is None:
            return f"No plan {plan_id}."
        if r[0] != "proposed":
            return f"Plan {plan_id} is {r[0]}, not waiting for approval."
        self.con.execute("UPDATE plans SET status='approved', approved_at=? WHERE plan_id=?", (now(), plan_id))
        self.con.execute("UPDATE orders SET status='approved' WHERE plan_id=? AND status='proposed'", (plan_id,))
        self.con.commit()
        self.log("approve", plan_id)
        return f"Plan {plan_id} approved. " + (self.place_approved() if place else "")

    def reject(self, plan_id):
        self.con.execute("UPDATE plans SET status='rejected' WHERE plan_id=? AND status='proposed'", (plan_id,))
        self.con.execute("UPDATE orders SET status='rejected' WHERE plan_id=? AND status='proposed'", (plan_id,))
        self.con.commit()
        self.log("reject", plan_id)
        return f"Plan {plan_id} rejected; nothing will be placed."

    # --- placement (idempotent)
    def place_approved(self, amo=True):
        if self.halted():
            return "Trading is halted (/resume to allow orders again); nothing placed."
        if self.live and not self.broker.token_ok():
            self.notify("Kite login needed to place approved orders: " + login_url(_env()) +
                        "\nLog in, then paste the address Zerodha sends you to here.")
            return "Waiting for a Kite login."
        todo = self.con.execute("SELECT tag, symbol, side, qty, limit_px, trade_day FROM orders WHERE status='approved' "
                                "ORDER BY trade_day, CASE side WHEN 'SELL' THEN 0 ELSE 1 END, item").fetchall()
        if not todo:
            return "Nothing to place."
        try:
            existing = {o["tag"]: o for o in self.broker.orders() if o.get("tag")}
            cash = self.broker.cash() if self.live else self.cash()
        except Exception as e:  # noqa: BLE001
            self.notify(f"EXEC API error before placing: {type(e).__name__}: {str(e)[:200]}")
            return "API error; nothing placed."
        open_buys = sum(q * p for q, p in self.con.execute(
            "SELECT qty - filled_qty, limit_px FROM orders WHERE status='placed' AND side='BUY'"))
        avail = cash - open_buys
        placed, deferred = [], []
        for tag, sym, side, qty, px, day in todo:
            if tag in existing:   # already at the broker (e.g. crash after sending): record, never resend
                self.con.execute("UPDATE orders SET status='placed', broker_id=? WHERE tag=?", (existing[tag]["broker_id"], tag))
                self.log("idempotent", f"{tag} already at broker as {existing[tag]['broker_id']}; not re-sent")
                continue
            n_day = self.con.execute("SELECT COUNT(*) FROM orders WHERE trade_day=? AND broker_id IS NOT NULL", (day,)).fetchone()[0]
            if n_day >= self.ec["max_orders_per_day"]:
                deferred.append((tag, "daily order limit"))
                continue
            if qty * px > self.ec["max_order_value"] * 1.0001:
                self.con.execute("UPDATE orders SET status='blocked', note='above max order value' WHERE tag=?", (tag,))
                self.log("block", f"{tag} {sym} Rs {qty * px:,.0f} above max order value")
                continue
            if side == "BUY" and qty * px * 1.0013 > avail:
                deferred.append((tag, "not enough cash yet"))
                continue
            try:
                kw = {"trade_day": day} if isinstance(self.broker, DryRunBroker) else {}
                bid = self.broker.place(sym, side, qty, px, tag, amo, **kw)
            except PermissionError as e:
                self.halt(f"placement refused: {e}")
                self.notify(f"EXEC halted: {e}")
                return "Live orders are locked."
            except Exception as e:  # noqa: BLE001
                self.log("api_error", f"{tag}: {type(e).__name__}")
                self.notify(f"EXEC API error placing {side} {sym}: {type(e).__name__}: {str(e)[:200]}")
                continue
            if side == "BUY":
                avail -= qty * px * 1.0013
            self.con.execute("UPDATE orders SET status='placed', broker_id=? WHERE tag=?", (bid, tag))
            placed.append(f"{side} {sym} x{qty} @ {px}")
        for tag, why in deferred:
            self.con.execute("UPDATE orders SET note=? WHERE tag=?", (why, tag))
            self.log("defer", f"{tag}: {why} (tries again at the next run)")
        self.con.commit()
        mode = "LIVE" if self.live else "DRY-RUN (logged, not sent)"
        return f"{mode}: placed {len(placed)}" + (f", deferred {len(deferred)}" if deferred else "") + \
            ("\n  " + "\n  ".join(placed) if placed else "")

    # --- fills
    def next_trading_day(self, d):
        hol = {r[0] for r in self.con.execute("SELECT date FROM holidays")}
        n = d + timedelta(days=1)
        while n.weekday() >= 5 or n.isoformat() in hol:
            n += timedelta(days=1)
        return n

    def sync(self, today):
        """Pull order status, apply new fills to the book, schedule retries for the remaining quantity."""
        from auditor.engine import costs_dict
        from .costs import buy_charges, sell_charges
        rows = self.con.execute("SELECT tag, plan_id, item, symbol, side, qty, filled_qty, applied_qty, attempt, trade_day, "
                                "broker_id FROM orders WHERE status='placed'").fetchall()
        if not rows:
            return []
        try:
            bo = {o["tag"]: o for o in self.broker.orders() if o.get("tag")}
        except Exception as e:  # noqa: BLE001
            self.notify(f"EXEC API error reading orders: {type(e).__name__}: {str(e)[:200]}")
            return []
        costs = costs_dict(self.cfg["audit"])
        msgs = []
        for tag, plan_id, item, sym, side, qty, filled0, applied, attempt, day, bid in rows:
            o = bo.get(tag)
            if o is None:
                continue
            new = o["filled"] - (applied or 0)
            if new > 0:
                v = new * o["avg"]
                if side == "BUY":
                    ch = buy_charges(v, costs)
                    self.set("cash", self.cash() - v - ch)
                    self.con.execute("INSERT INTO book VALUES (?,?,?,?) ON CONFLICT(symbol) DO UPDATE SET qty=qty+excluded.qty, "
                                     "cost=cost+excluded.cost", (sym, new, v + ch, day))
                else:
                    ch = sell_charges(v, costs)
                    self.set("cash", self.cash() + v - ch)
                    q0, c0 = self.con.execute("SELECT qty, cost FROM book WHERE symbol=?", (sym,)).fetchone()
                    self.con.execute("UPDATE book SET qty=?, cost=? WHERE symbol=?", (q0 - new, c0 * (q0 - new) / q0 if q0 else 0, sym))
                    self.con.execute("DELETE FROM book WHERE qty <= 0")
                self.con.execute("UPDATE orders SET filled_qty=?, avg_px=?, applied_qty=? WHERE tag=?", (o["filled"], o["avg"], o["filled"], tag))
                msgs.append(f"FILLED {side} {sym} {new} @ {o['avg']:,.2f}" + (" (partial)" if o["filled"] < qty else ""))
            if o["status"] in TERMINAL:
                left = qty - o["filled"]
                st = "filled" if left == 0 else ("rejected" if o["status"] == "REJECTED" and o["filled"] == 0 else
                                                  "partial" if o["filled"] else "unfilled")
                self.con.execute("UPDATE orders SET status=?, note=? WHERE tag=?", (st, (o.get("msg") or "")[:200], tag))
                if left > 0:
                    msgs.append(self._retry(plan_id, item, sym, side, left, attempt, day, today, st, o.get("msg")))
        self.con.commit()
        return [m for m in msgs if m]

    def _retry(self, plan_id, item, sym, side, left, attempt, day, today, why, msg):
        dec = self.con.execute("SELECT decision FROM plans WHERE plan_id=?", (plan_id,)).fetchone()[0]
        first = self.con.execute("SELECT MIN(trade_day) FROM orders WHERE plan_id=? AND item=?", (plan_id, item)).fetchone()[0]
        nxt = self.next_trading_day(today)
        days = np.busday_count(first, nxt.isoformat())
        if side == "BUY" and days >= self.ec["max_buy_retry_days"]:
            self.log("expire", f"{plan_id} BUY {sym}: not filled within {self.ec['max_buy_retry_days']} trading days ({why})")
            return f"BUY {sym} expired after {self.ec['max_buy_retry_days']} days unfilled"
        tag = make_tag(dec, item, side, attempt + 1)
        self.con.execute("INSERT OR IGNORE INTO orders (tag, plan_id, item, symbol, side, qty, limit_px, value, reason, attempt, "
                         "trade_day, status, created, note) VALUES (?,?,?,?,?,?,NULL,NULL,?,?,?,?,?,?)",
                         (tag, plan_id, item, sym, side, left, f"retry of {why}", attempt + 1, nxt.isoformat(),
                          "retry", now(), (msg or "")[:200]))
        self.log("retry", f"{side} {sym} x{left} ({why}{': ' + msg if msg else ''}) -> retry {attempt + 1} on {nxt}")
        return f"RETRY {side} {sym} x{left} on {nxt} ({why})"

    def price_retries(self, prev_close):
        """Retries get a fresh limit from the latest close and are placed without new approval."""
        ec = self.ec
        for tag, sym, side, qty in self.con.execute("SELECT tag, symbol, side, qty FROM orders WHERE status='retry'").fetchall():
            if sym not in prev_close:
                self.log("retry_hold", f"{tag} {sym}: no price today, retry kept")
                continue
            up = side == "SELL"
            lim = tick_round(prev_close[sym] * (1 - ec["sell_limit_below_close"] if up else 1 + ec["buy_limit_above_close"]), ec["tick"], up)
            self.con.execute("UPDATE orders SET limit_px=?, value=?, status='approved' WHERE tag=?", (lim, lim * qty, tag))
        self.con.commit()

    # --- safety
    def stop(self, why="/stop from Telegram"):
        self.halt(why)
        n = 0
        for tag, bid in self.con.execute("SELECT tag, broker_id FROM orders WHERE status='placed'").fetchall():
            try:
                self.broker.cancel(bid, amo=True)
                n += 1
            except Exception as e:  # noqa: BLE001
                self.log("api_error", f"cancel {tag}: {type(e).__name__}")
        self.con.execute("UPDATE orders SET status='cancelled', note='stopped' WHERE status IN ('approved','retry','proposed')")
        self.con.execute("UPDATE plans SET status='stopped' WHERE status IN ('proposed','approved')")
        self.con.commit()
        return f"STOPPED: {n} open orders cancelled, all new orders blocked. /resume to allow trading again."

    def resume(self):
        self.set("halted", "0")
        self.log("resume", "trading allowed again")
        return "Resumed: orders can be placed again (nothing is re-sent automatically)."

    def reconcile_now(self):
        if self.live and not self.broker.token_ok():
            return "skipped (no Kite login today)"
        try:
            bpos, bcash = self.broker.holdings(), self.broker.cash()
        except Exception as e:  # noqa: BLE001
            self.notify(f"EXEC API error in reconciliation: {type(e).__name__}: {str(e)[:200]}")
            return "skipped (API error)"
        mm = reconcile(self.book(), self.cash(), bpos, bcash, self.ec["dedicated_account"], self.ec["cash_tolerance"])
        if mm:
            self.halt("reconciliation mismatch: " + "; ".join(mm))
            self.stop("reconciliation mismatch")
            self.notify("EXEC HALTED - broker and book disagree:\n  " + "\n  ".join(mm) + "\nAll orders cancelled. Check, then /resume.")
            return "MISMATCH -> halted"
        self.set("last_reconcile", now())
        return "OK"

    def status_text(self, prev_close=None):
        b = self.book()
        val = self.cash() + sum(q * (prev_close or {}).get(s, 0.0) for s, q in b.items())
        lines = [f"Mode: {'LIVE' if self.live else 'DRY-RUN'}; {'HALTED: ' + str(self.get('halt_reason')) if self.halted() else 'trading allowed'}",
                 f"Book: cash Rs {self.cash():,.0f}, {len(b)} holdings" + (f", value ~Rs {val:,.0f}" if prev_close else "")]
        for st in ("proposed", "approved", "placed", "retry"):
            n = self.con.execute("SELECT COUNT(*) FROM orders WHERE status=?", (st,)).fetchone()[0]
            if n:
                lines.append(f"  orders {st}: {n}")
        return "\n".join(lines)

    # --- Telegram commands (pure dispatch; the listener feeds messages in)
    def handle(self, text):
        t = (text or "").strip()
        if "request_token=" in t:
            return self.login_from_redirect(t)
        parts = t.split()
        cmd = parts[0].lower() if parts else ""
        arg = parts[1] if len(parts) > 1 else None
        if cmd == "/stop":
            return self.stop()
        if cmd == "/resume":
            return self.resume()
        if cmd == "/status":
            return self.status_text()
        if cmd == "/approve" and arg:
            return self.approve(arg)
        if cmd == "/reject" and arg:
            return self.reject(arg)
        if cmd == "/login":
            return "Log in here (Zerodha's page, 2FA): " + login_url(_env()) + "\nThen paste the address you land on."
        return "Commands: /approve <plan>, /reject <plan>, /stop, /resume, /status, /login"

    def login_from_redirect(self, text):
        from urllib.parse import parse_qs, urlparse
        q = parse_qs(urlparse(text.strip().split()[0]).query)
        rt = (q.get("request_token") or [None])[0]
        env = _env()
        if not rt or not env.get("KITE_API_KEY") or not env.get("KITE_API_SECRET"):
            return "Could not read a request token (or KITE_API_KEY / KITE_API_SECRET missing in .env)."
        try:
            save_token(KiteREST.session(env["KITE_API_KEY"], rt, env["KITE_API_SECRET"]))
        except Exception as e:  # noqa: BLE001
            return f"Login exchange failed: {type(e).__name__}"
        self.broker = KiteBroker(self.cfg) if self.live else self.broker
        out = "Kite login saved (valid until ~06:00)."
        if self.con.execute("SELECT 1 FROM orders WHERE status='approved'").fetchone():
            out += " " + self.place_approved()
        return out


# ---------------------------------------------------------------- planning from the paper/backtest code

def planned_trades(ctx, over, book, decision):
    """One-session run of the audit engine from the real book -> (sells {symbol: reason}, buys [symbol, best first])."""
    from auditor import engine, signals
    a = copy.deepcopy(ctx.a)
    a.update(over)
    dec, S = ctx.S("monthly")
    T = len(ctx.cal)
    last = T - 1
    syms = list(ctx.X["syms"])
    col = {s: k for k, s in enumerate(syms)}
    unknown = [s for s in book if s not in col]
    pos = {col[s]: {"sh": float(q), "sh_raw": q, "px": 1.0, "px_raw": 1.0, "cost": 1.0, "ch": 0.0, "buy_stt": 0.0,
                    "bi": last, "slip": 0.0} for s, q in book.items() if s in col}
    sw = ctx.switch(a["switch"]["buffer"])
    plan = signals.make_plan(S, a, dec, ctx.sector, "A", None, sw, None, None)
    D = dict(ctx.base_D, EXIT_VETO=S["exit_veto"])
    r = engine.run(D, last, T, plan, [last] if decision else [], a, tax_on=False, stop_pct=a.get("stop_pct"),
                   emit_pending=True, init={"cash": 0.0, "pos": pos})
    return {syms[j]: w for j, w in r["pending_sells"].items()}, [syms[j] for j in r["pending_buys"]], unknown


def refresh_holidays(ex):
    from . import nse
    try:
        j = nse.NSEClient().get("https://www.nseindia.com/api/holiday-master?type=trading", api=True).json()
        days = [datetime.strptime(x["tradingDate"], "%d-%b-%Y").date().isoformat() for x in j.get("CM", [])]
        ex.con.executemany("INSERT OR IGNORE INTO holidays VALUES (?)", [(d,) for d in days])
        ex.con.commit()
        return len(days)
    except Exception as e:  # noqa: BLE001
        ex.log("holidays", f"NSE holiday list not refreshed: {type(e).__name__} (weekday rule used)")
        return 0


def compare_with_paper(cfg, ex):
    """Dry-run/live orders of each decision vs the paper book's trades filled on the same trade day -> paper_compare."""
    pdb = ROOT / cfg["paper"]["db"]
    if not pdb.exists():
        return []
    pc = sqlite3.connect(pdb)
    out = []
    for plan_id, decision, pstatus in ex.con.execute("SELECT plan_id, decision, status FROM plans WHERE kind='rebalance' "
                                                     "AND status NOT IN ('proposed')").fetchall():
        if ex.con.execute("SELECT 1 FROM paper_compare WHERE decision=?", (decision,)).fetchone():
            continue
        if ex.con.execute("SELECT 1 FROM orders WHERE plan_id=? AND status IN ('approved','placed','retry')", (plan_id,)).fetchone():
            continue   # still working
        row = pc.execute("SELECT buys, sells FROM decisions WHERE book=? AND date=?", (cfg["exec"]["book"], decision)).fetchone()
        if row is None:
            continue
        pbuys, psells = json.loads(row[0]), json.loads(row[1])
        fills = {}
        bk = cfg["exec"]["book"]
        win = "> ? AND {c} <= date(?, '+10 day')"
        for s, sh, px in pc.execute("SELECT symbol, shares, entry_px FROM holdings WHERE book=? AND entry_date " + win.format(c="entry_date") +
                                    " UNION ALL SELECT symbol, shares, entry_px FROM trades WHERE book=? AND entry_date " + win.format(c="entry_date"),
                                    (bk, decision, decision, bk, decision, decision)):
            fills.setdefault((s, "BUY"), (sh, px))
        for s, sh, px in pc.execute("SELECT symbol, shares, exit_px FROM trades WHERE book=? AND exit_date " + win.format(c="exit_date"),
                                    (bk, decision, decision)):
            fills.setdefault((s, "SELL"), (sh, px))
        ex_orders = {}
        for s, side, q, lim, f, a in ex.con.execute("SELECT symbol, side, qty, limit_px, filled_qty, avg_px FROM orders "
                                                     "WHERE plan_id=? ORDER BY attempt", (plan_id,)):
            e = ex_orders.setdefault((s, side), [0, lim, 0, None])
            e[0] = max(e[0], q)
            e[2] += f or 0
            e[3] = a or e[3]
        keys = {(s, "BUY") for s in pbuys} | {(s, "SELL") for s in psells} | set(ex_orders)
        for s, side in sorted(keys):
            pq, ppx = fills.get((s, side), (None, None)) if (s in pbuys or s in psells) else (None, None)
            e = ex_orders.get((s, side), [None, None, 0, None])
            note = f"plan {pstatus}, not placed" if pstatus in ("expired", "rejected", "stopped") else                 "only in paper" if e[0] is None else ("only in exec" if pq is None and not (s in pbuys or s in psells) else
                                                          "limit not filled" if e[2] == 0 else "")
            ex.con.execute("INSERT OR REPLACE INTO paper_compare VALUES (?,?,?,?,?,?,?,?,?,?)",
                           (decision, s, side, pq, ppx, e[0], e[1], e[2], e[3], note))
            out.append((decision, s, side, pq, ppx, e[0], e[1], e[2], e[3], note))
        ex.con.commit()
    if out:
        pd.DataFrame(out, columns=["decision", "symbol", "side", "paper_qty", "paper_px", "exec_qty", "exec_limit",
                                   "exec_filled", "exec_px", "note"]).to_csv(ROOT / "data" / "exec_vs_paper.csv", index=False)
    return out


def daily(cfg, today=None, notify=None, ctx=None, broker=None, db=None):
    from .paper import telegram
    from .paper_live import build_ctx
    ec = cfg["exec"]
    today = today or date.today()
    notify = notify or telegram
    con = sqlite3.connect(db or ROOT / ec["db"], timeout=60)
    con.executescript(SCHEMA)
    ctx = ctx or build_ctx(cfg)[0]
    X, cal = ctx.X, ctx.cal
    last = cal[-1].date()
    syms = list(X["syms"])
    craw = X["Craw"][-1]
    prev_close = {s: float(craw[k]) for k, s in enumerate(syms) if craw[k] == craw[k]}
    raw = {k: X[k] / X["M"] for k in ("O", "H", "L")}
    idx = {d.date().isoformat(): k for k, d in enumerate(cal)}
    col = {s: k for k, s in enumerate(syms)}

    def bars(sym, day):
        k, j = idx.get(day), col.get(sym)
        if k is None or j is None:
            return None
        return float(raw["O"][k, j]), float(raw["H"][k, j]), float(raw["L"][k, j])
    from auditor.engine import costs_dict
    live = live_unlocked(cfg)
    if broker is None:
        broker = KiteBroker(cfg) if live else DryRunBroker(con, ec["capital"], bars, costs_dict(cfg["audit"]))
    ex = Executor(cfg, broker=broker, notify=notify, con=con)
    if len(ex.con.execute("SELECT date FROM holidays").fetchall()) == 0 or today.day == 1:
        refresh_holidays(ex)
    msgs = []
    if (today - last).days > 4:
        msgs.append(f"WARNING: latest prices are from {last}; planning skipped.")
    fills = ex.sync(today)
    rec = ex.reconcile_now()
    if not ex.halted() and (today - last).days <= 4 and last.isoformat() >= ec["start"]:
        trade_day = ex.next_trading_day(last)
        decision = trade_day.month != last.month
        over = cfg["paper"]["books"][ec["book"]]
        sells, buys, unknown = planned_trades(ctx, over, ex.book(), decision)
        if unknown:
            ex.halt(f"held symbols not in today's data (renamed/suspended?): {unknown}")
            notify(f"EXEC halted: held symbols not found in today's data: {unknown}")
        else:
            items = size_orders(sells, buys if decision else [], ex.book(), ex.cash(), prev_close, {**ec, "slots": over["slots"]})
            if items:
                kind = "rebalance" if decision else "veto"
                ex.create_plan(f"{kind}-{last.isoformat()}", last.isoformat(), kind, items, trade_day.isoformat())
            elif decision:
                msgs.append(f"Month-end {last}: no orders (switch {'ON' if ctx.switch(ctx.a['switch']['buffer'])[-1] else 'OFF'}, nothing to sell).")
        # plans nobody approved before their trade day are dropped
        for pid, in ex.con.execute("SELECT plan_id FROM plans p WHERE status='proposed' AND EXISTS (SELECT 1 FROM orders o "
                                   "WHERE o.plan_id=p.plan_id AND o.trade_day <= ?)", (last.isoformat(),)).fetchall():
            ex.con.execute("UPDATE plans SET status='expired' WHERE plan_id=?", (pid,))
            ex.con.execute("UPDATE orders SET status='expired' WHERE plan_id=? AND status='proposed'", (pid,))
            ex.log("expire", f"plan {pid} not approved before its trade day")
        ex.con.commit()
        ex.price_retries(prev_close)
        msgs.append(ex.place_approved())
    cmp_ = compare_with_paper(cfg, ex)
    if cmp_:
        same = sum(1 for r in cmp_ if not r[9])
        qd = sum(1 for r in cmp_ if not r[9] and r[3] is not None and r[7] is not None and r[3] != r[7])
        msgs.append(f"Exec vs paper ({cmp_[0][0]}): same stock and side {same}/{len(cmp_)}, quantity differs on {qd}; "
                    "details data/exec_vs_paper.csv")
    hb = [f"EXEC heartbeat {now()} (data to {last})", ex.status_text(prev_close), f"Reconciliation: {rec}"] + fills + [m for m in msgs if m]
    if live and not broker.token_ok():
        hb.append("No Kite login today. Needed for orders/fills/reconciliation: /login")
    if ec.get("heartbeat", True):
        notify("\n".join(hb))
    return ex


def listen(cfg):
    """Telegram long-poll loop; only the owner's chat is obeyed."""
    from .paper import telegram
    env = _env()
    tok, chat = env.get("TELEGRAM_BOT_TOKEN"), str(env.get("TELEGRAM_CHAT_ID", ""))
    if not tok or not chat:
        raise SystemExit("TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID missing in .env")
    con = sqlite3.connect(ROOT / cfg["exec"]["db"], timeout=60)
    con.executescript(SCHEMA)
    ex = Executor(cfg, broker=None, notify=telegram, con=con)
    fails = 0
    while True:
        try:
            off = int(ex.get("tg_offset", "0"))
            r = requests.get(f"https://api.telegram.org/bot{tok}/getUpdates", params={"timeout": 50, "offset": off}, timeout=65)
            r.raise_for_status()
            fails = 0
            for u in r.json().get("result", []):
                ex.set("tg_offset", u["update_id"] + 1)
                m = u.get("message") or {}
                if str(m.get("chat", {}).get("id")) != chat:
                    continue
                # broker for this command: live Kite or the dry-run simulator (fills are resolved by the daily run)
                ex.live = live_unlocked(cfg)
                ex.broker = KiteBroker(cfg) if ex.live else DryRunBroker(con, cfg["exec"]["capital"])
                try:
                    reply = ex.handle(m.get("text", ""))
                except Exception as e:  # noqa: BLE001
                    reply = f"Error: {type(e).__name__}: {str(e)[:200]}"
                telegram(reply)
        except requests.RequestException as e:
            fails += 1
            print(f"listener network error {type(e).__name__} (#{fails})", flush=True)
            time.sleep(min(300, 5 * 2 ** min(fails, 6)))


def main(cfg, args):
    if args.job == "run":
        return daily(cfg)
    if args.job == "listen":
        return listen(cfg)
    if args.job == "status":
        con = sqlite3.connect(ROOT / cfg["exec"]["db"])
        con.executescript(SCHEMA)
        print(Executor(cfg, broker=None, con=con).status_text())
        return
    if args.job == "kite-check":
        b = KiteBroker(cfg)
        if not b.token_ok():
            print("No valid Kite login. Use /login in Telegram (or log in and paste the redirect address to the bot).")
            return
        print("Kite OK. Funds (net): Rs {:,.0f}; holdings: {}".format(b.cash(), len(b.holdings())))
