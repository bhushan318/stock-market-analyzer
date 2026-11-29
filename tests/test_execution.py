"""Live execution (trader/execution.py) with a mocked Kite client: approval, restart without duplicates, partial
fills, circuit retries, reconciliation mismatch, /stop, the live lock, sizing and the dry-run broker."""

import sqlite3
from datetime import date

import pytest

from trader import execution as X

CFG = {"exec": {"mode": "dry_run", "db": ":memory:", "book": "final", "capital": 100000, "start": "2026-11-30",
                "buy_limit_above_close": 0.005, "sell_limit_below_close": 0.005, "tick": 0.05, "max_orders_per_day": 12,
                "max_order_value": 15000, "max_buy_retry_days": 5, "dedicated_account": True, "cash_tolerance": 500,
                "heartbeat": True},
       "audit": {"brokerage": 0.0, "dp_charge": 15.93, "slippage": 0.0015}}


class FakeKite:
    """Broker interface double: records placed orders; tests set fills/status per tag."""

    def __init__(self, cash=100000.0):
        self.placed, self.cancelled, self.state = [], [], {}
        self.pos, self.money = {}, cash

    def token_ok(self):
        return True

    def orders(self):
        return [{"tag": t, "broker_id": f"K{t}", "status": st["status"], "symbol": st["symbol"], "filled": st["filled"],
                 "avg": st["avg"], "qty": st["qty"], "msg": st.get("msg")} for t, st in self.state.items()]

    def place(self, symbol, side, qty, price, tag, amo):
        self.placed.append((symbol, side, qty, price, tag))
        self.state[tag] = {"status": "OPEN", "symbol": symbol, "filled": 0, "avg": 0.0, "qty": qty}
        return f"K{tag}"

    def cancel(self, broker_id, amo=False):
        self.cancelled.append(broker_id)

    def holdings(self):
        return dict(self.pos)

    def cash(self):
        return self.money

    def fill(self, tag, filled, avg, status="COMPLETE", msg=None):
        self.state[tag].update({"filled": filled, "avg": avg, "status": status, "msg": msg})


def ex_with(broker, msgs=None):
    con = sqlite3.connect(":memory:")
    return X.Executor(CFG, broker=broker, notify=(msgs.append if msgs is not None else (lambda t: None)), con=con)


ITEMS = [{"symbol": "AAA", "side": "BUY", "qty": 50, "limit": 200.0, "value": 10000.0, "reason": "rank"},
         {"symbol": "BBB", "side": "BUY", "qty": 20, "limit": 450.0, "value": 9000.0, "reason": "rank"}]


def test_nothing_placed_before_approval_then_placed_once():
    k, msgs = FakeKite(), []
    ex = ex_with(k, msgs)
    ex.create_plan("rebalance-2026-11-30", "2026-11-30", "rebalance", ITEMS, "2026-12-01")
    assert "/approve rebalance-2026-11-30" in msgs[-1] and "AAA x50" in msgs[-1]
    ex.place_approved()
    assert k.placed == []
    ex.approve("rebalance-2026-11-30")
    assert [p[0] for p in k.placed] == ["AAA", "BBB"] and k.placed[0][4] == "MO26113001B1"
    ex.place_approved()
    assert len(k.placed) == 2


def test_restart_does_not_duplicate_orders():
    k = FakeKite()
    con = sqlite3.connect(":memory:")
    ex = X.Executor(CFG, broker=k, notify=lambda t: None, con=con)
    ex.create_plan("p1", "2026-11-30", "rebalance", ITEMS, "2026-12-01")
    ex.approve("p1")
    # crash after the broker accepted the orders but before our DB recorded them
    con.execute("UPDATE orders SET status='approved', broker_id=NULL")
    ex2 = X.Executor(CFG, broker=k, notify=lambda t: None, con=con)
    ex2.place_approved()
    assert len(k.placed) == 2
    assert {r[0] for r in con.execute("SELECT status FROM orders")} == {"placed"}


def test_partial_fill_recorded_and_remainder_retried():
    k = FakeKite()
    ex = ex_with(k)
    ex.create_plan("p1", "2026-11-30", "rebalance", ITEMS[:1], "2026-12-01")
    ex.approve("p1")
    k.fill("MO26113001B1", 30, 199.5, status="CANCELLED", msg="day order expired")
    ex.sync(date(2026, 12, 1))
    assert ex.book() == {"AAA": 30}
    assert ex.cash() < 100000 - 30 * 199.5
    r = ex.con.execute("SELECT tag, qty, status, attempt, trade_day FROM orders WHERE attempt=2").fetchone()
    assert r == ("MO26113001B2", 20, "retry", 2, "2026-12-02")
    ex.price_retries({"AAA": 201.0})
    ex.place_approved()
    assert k.placed[-1][:4] == ("AAA", "BUY", 20, 202.0)    # 201 x 1.005 = 202.005 -> 202.00 (rounded down to tick)
    ex.sync(date(2026, 12, 2))                               # still open: nothing applied twice
    assert ex.book() == {"AAA": 30}


def test_circuit_blocked_buy_retries_and_expires_after_window():
    k, msgs = FakeKite(), []
    ex = ex_with(k, msgs)
    ex.create_plan("p1", "2026-11-30", "rebalance", ITEMS[:1], "2026-12-01")
    ex.approve("p1")
    day = date(2026, 12, 1)
    for attempt in range(1, 7):
        tag = X.make_tag("2026-11-30", 1, "BUY", attempt)
        if tag not in k.state:
            break
        k.fill(tag, 0, 0.0, status="CANCELLED", msg="upper circuit")
        ex.sync(day)
        ex.price_retries({"AAA": 200.0})
        ex.place_approved()
        day = ex.next_trading_day(day)
    retries = ex.con.execute("SELECT COUNT(*) FROM events WHERE kind='retry'").fetchone()[0]
    assert retries == 4 and len(k.placed) == 5
    assert ex.con.execute("SELECT COUNT(*) FROM events WHERE kind='expire'").fetchone()[0] == 1
    assert ex.book() == {}


def test_reconciliation_mismatch_halts_and_cancels():
    k, msgs = FakeKite(), []
    ex = ex_with(k, msgs)
    ex.create_plan("p1", "2026-11-30", "rebalance", ITEMS, "2026-12-01")
    ex.approve("p1")
    k.pos = {"AAA": 50}                       # broker shows a holding the book does not have
    assert ex.reconcile_now() == "MISMATCH -> halted"
    assert ex.halted() and len(k.cancelled) == 2 and "AAA: book 0 vs broker 50" in msgs[-1]
    ex.create_plan("p2", "2026-12-31", "rebalance", ITEMS, "2027-01-01")
    ex.approve("p2")
    assert len(k.placed) == 2                 # halted: nothing new placed


def test_stop_command_cancels_and_blocks():
    k = FakeKite()
    ex = ex_with(k)
    ex.create_plan("p1", "2026-11-30", "rebalance", ITEMS, "2026-12-01")
    ex.approve("p1")
    out = ex.handle("/stop")
    assert out.startswith("STOPPED: 2 open orders cancelled") and ex.halted()
    ex.create_plan("p2", "2026-12-31", "rebalance", ITEMS, "2027-01-01")
    assert "halted" in ex.handle("/approve p2")
    assert len(k.placed) == 2
    ex.handle("/resume")
    assert not ex.halted()


def test_cash_and_order_caps():
    k = FakeKite(cash=12000.0)
    ex = ex_with(k)
    ex.live = True                            # use broker cash; placement still goes to the fake
    big = [{"symbol": "CCC", "side": "BUY", "qty": 100, "limit": 200.0, "value": 20000.0, "reason": "rank"}]
    ex.create_plan("p1", "2026-11-30", "rebalance", ITEMS + big, "2026-12-01")
    ex.approve("p1")
    st = dict(ex.con.execute("SELECT symbol, status FROM orders"))
    assert [p[0] for p in k.placed] == ["AAA"]          # BBB waits for cash, CCC above Rs 15,000
    assert st["BBB"] == "approved" and st["CCC"] == "blocked"


def test_live_lock_refuses_real_orders():
    b = X.KiteBroker(CFG, env={}, rest=object())
    with pytest.raises(PermissionError):
        b.place("AAA", "BUY", 1, 100.0, "T", True)
    live_cfg = {**CFG, "exec": {**CFG["exec"], "mode": "live"}}
    assert not X.live_unlocked(live_cfg, env={})
    assert not X.live_unlocked(CFG, env={"EXEC_LIVE": X.LIVE_PHRASE})
    assert X.live_unlocked(live_cfg, env={"EXEC_LIVE": X.LIVE_PHRASE})


def test_sizing_limits_and_tags():
    items = X.size_orders({"OLD": "rank"}, ["NEW"], {"OLD": 10}, 90000.0, {"OLD": 1000.0, "NEW": 333.33},
                          {**CFG["exec"], "slots": 10})
    sell, buy = items
    assert sell["side"] == "SELL" and sell["qty"] == 10 and sell["limit"] == 995.0
    assert buy["limit"] == 334.95 and buy["qty"] == int(10000 // (334.95 * 1.0013))
    assert X.make_tag("2026-11-30", 3, "SELL", 12) == "MO26113003SC" and len(X.make_tag("2026-11-30", 99, "B", 35)) <= 20
    assert X.reconcile({"A": 5}, 1000, {"A": 5, "Z": 1}, 1000, False, 500) == []
    assert X.reconcile({"A": 5}, 1000, {"A": 5, "Z": 1}, 1000, True, 500) == ["Z: book 0 vs broker 1"]


def test_dry_run_broker_fills_from_bhavcopy():
    con = sqlite3.connect(":memory:")
    con.executescript(X.SCHEMA)
    from trader.audit.engine import costs_dict
    bars = {("AAA", "2026-12-01"): (199.0, 205.0, 198.0), ("BBB", "2026-12-01"): (460.0, 470.0, 455.0)}
    b = X.DryRunBroker(con, 100000, lambda s, d: bars.get((s, d)), costs_dict(CFG["audit"]))
    ex = X.Executor(CFG, broker=b, notify=lambda t: None, con=con)
    ex.create_plan("p1", "2026-11-30", "rebalance", ITEMS, "2026-12-01")
    ex.approve("p1")
    ex.sync(date(2026, 12, 1))
    assert ex.book() == {"AAA": 50}           # AAA low 198 <= 200 filled at the open 199; BBB low 455 > 450 not
    assert ex.reconcile_now() == "OK"
    assert ex.con.execute("SELECT status FROM orders WHERE tag='MO26113002B2'").fetchone() == ("retry",)
