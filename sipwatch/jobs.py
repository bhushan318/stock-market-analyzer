"""Scheduled jobs: daily (07:30 IST), weekly (Saturday 09:00), disk (every 15 min), plus manual commands.
Silent except for alerts, the one-line daily heartbeat, the weekly summary and the yearly March/April messages."""

import os
from datetime import date, datetime, timedelta

import pandas as pd
import yaml

from . import ROOT, alerts as A, calc, disk as D, reports, sources as S, store

FACTS = ROOT / "sipwatch" / "fund_facts.yaml"
DAILY_SCOPE = ["stale:", "fetch:", "facts:", "fund:", "sip:", "harvest:", "rebalance:", "job:weekly", "job:disk"]
DISK_SCOPE = ["disk:", "job:daily"]


def _repeat(cfg):
    a = cfg["alerts"]
    return {"disk": a["disk_repeat_hours"], "job": a["disk_repeat_hours"]} | {k: a["repeat_hours"] for k in ("data", "sip", "fund", "harvest", "rebalance")}


def _send(cfg, con, found, scope, now, send):
    out = store.process_alerts(con, found, scope, _repeat(cfg), now)
    for a in out:
        send(A.guard(a.text, a.kind))
    return out


# ---------------------------------------------------------------- facts

def load_facts(path=FACTS):
    """-> (latest per code {code: dict}, previous per code, latest as_of date). Only sourced numbers belong in the file."""
    if not os.path.exists(path):
        return {}, {}, None
    snaps = sorted((yaml.safe_load(open(path, encoding="utf-8")) or {}).get("snapshots") or [], key=lambda x: str(x["as_of"]))
    latest, prev = {}, {}
    for sn in snaps:
        for code, f in (sn.get("funds") or {}).items():
            if int(code) in latest:
                prev[int(code)] = latest[int(code)]
            latest[int(code)] = {**f, "as_of": str(sn["as_of"]), "source": f.get("source") or sn.get("source")}
    as_of = date.fromisoformat(str(snaps[-1]["as_of"])) if snaps else None
    return latest, prev, as_of


# ---------------------------------------------------------------- portfolio state

def holding_state(cfg, con, on=None):
    code = cfg["fund"]
    nav = store.nav_series(con, code) if code else pd.Series(dtype=float)
    isin = store.scheme_isin(con, code) if code else None
    tx = [t for t in store.txns(con) if (code and t["code"] == code) or (t["isin"] and isin and t["isin"] == isin)] if code else []
    lots, realised = calc.fifo(tx, cfg["tax"]["lt_days"]) if tx else ([], [])
    last_nav = float(nav.iloc[-1]) if len(nav) else None
    on = on or (nav.index[-1].date() if len(nav) else date.today())
    return {"code": code, "nav": nav, "tx": tx, "lots": lots, "realised": realised, "last_nav": last_nav, "on": on}


def next_instalment(cfg, today):
    ins = cfg["instalment"]
    if not ins.get("day") or not ins.get("start"):
        return None
    ds = A.expected_instalments(ins["day"], date.fromisoformat(str(ins["start"])), today + timedelta(days=62))
    nxt = [d for d in ds if d >= today]
    return nxt[0] if nxt else None


# ---------------------------------------------------------------- jobs

def daily(cfg, con, now=None, send=S.telegram, fetch=True):
    now = now or datetime.now()
    today = now.date()
    found, codes = [], [c for c in [cfg["fund"], cfg["runner_up"], *cfg["watch"]] if c]
    rows = []
    if fetch:
        try:
            rows = S.amfi_daily()
            store.save_nav(con, rows, set(codes))
            store.job_ok(con, "amfi")
        except Exception as e:  # noqa: BLE001
            store.job_error(con, "amfi", str(e))
            found += A.fetch_failed("AMFI NAV file", str(e)[:200])
        try:
            last = store.last_date(con, "tri", "name", cfg["index"] + " TRI") or today - timedelta(days=30)
            store.save_tri(con, [(n + " TRI", d, v) for n, d, v in S.nifty_tri(cfg["index"], last - timedelta(days=10), today)])
            store.job_ok(con, "tri")
        except Exception as e:  # noqa: BLE001
            store.job_error(con, "tri", str(e))
            found += A.fetch_failed("niftyindices TRI", str(e)[:200])
    for code in [c for c in (cfg["fund"], cfg["runner_up"]) if c]:
        if rows:
            found += A.scheme_changes(code, store.scheme_name(con, code), [r for r in rows if r["code"] == code])
        found += A.stale(f"NAV {code}", store.last_date(con, "nav", "code", code), today, cfg["alerts"]["stale_business_days"])
    found += A.stale(f"{cfg['index']} TRI", store.last_date(con, "tri", "name", cfg["index"] + " TRI"), today,
                     cfg["alerts"]["stale_business_days"])
    latest, prev, as_of = load_facts()
    found += A.facts_old(as_of, today, cfg["alerts"]["facts_max_age_days"])
    for code in [c for c in (cfg["fund"], cfg["runner_up"]) if c]:
        new, seen = latest.get(code), store.facts_seen(con, code) or prev.get(code)
        found += A.fund_facts_changes(code, seen, new)
        if new:
            store.set_facts_seen(con, code, new)
    ids = {int(k): v for k, v in (cfg.get("amfi_mf_ids") or {}).items()}
    if fetch and (today.weekday() == 0 or not store.job_last_ok(con, "ter")):      # TER: Mondays (and the first run)
        try:
            for code in [c for c in (cfg["fund"], cfg["runner_up"]) if c and c in ids]:
                t = S.amfi_ter(ids[code], f"{today:%m-%Y}", store.scheme_name(con, code) or "")
                if t:
                    old = store.facts_seen(con, -code)
                    found += A.fund_facts_changes(code, old, {**t, "as_of": t["date"]})
                    store.set_facts_seen(con, -code, {**t, "as_of": t["date"]})
            store.job_ok(con, "ter")
        except Exception as e:  # noqa: BLE001
            store.job_error(con, "ter", str(e))
            found += A.fetch_failed("AMFI TER", str(e)[:200])
    if cfg["fund"] and cfg["runner_up"]:
        tri = store.tri_series(con, cfg["index"] + " TRI")
        a, b = store.nav_series(con, cfg["fund"]), store.nav_series(con, cfg["runner_up"])
        if len(a) and len(b) and len(tri):
            end = min(a.index[-1], b.index[-1], tri.index[-1])
            start = end - pd.DateOffset(months=12)
            if a.index[0] <= start + pd.Timedelta(days=7) and b.index[0] <= start + pd.Timedelta(days=7):
                found += A.tracking_vs_runner_up(calc.tracking(a, tri, start, end), calc.tracking(b, tri, start, end),
                                                 cfg["alerts"]["track_margin"])
    st = holding_state(cfg, con)
    ins = cfg["instalment"]
    if ins.get("day") and ins.get("start"):
        exp = A.expected_instalments(ins["day"], date.fromisoformat(str(ins["start"])), today)
        rec = [date.fromisoformat(t["date"]) for t in st["tx"] if t["units"] > 0]
        found += A.sip_missing(exp, rec, today, cfg["alerts"]["sip_grace_days"])
    has_lt = any((today - l.date).days > cfg["tax"]["lt_days"] for l in st["lots"])
    hw = A.harvest_window(today, has_lt)
    found += hw
    if store.job_last_ok(con, "started") is None:
        store.job_ok(con, "started")                         # first run of this check: count missed jobs from now
    started = store.job_last_ok(con, "started")
    found += A.job_missed("weekly", store.job_last_ok(con, "weekly"), now, 8 * 24, since=started)
    found += A.job_missed("disk", store.job_last_ok(con, "disk"), now, 2, since=started)
    if len(cfg["targets"]) >= 2 and not store.job_last_ok(con, f"rebalance:{today:%Y-%m}"):
        found += A.rebalance(calc.drift(cfg.get("values") or {}, cfg["targets"]))
        store.job_ok(con, f"rebalance:{today:%Y-%m}")
    sent = _send(cfg, con, found, DAILY_SCOPE, now, send)
    if any(a.kind == "harvest" for a in sent):
        send(harvest(cfg, con, today))
    if today.month == 4 and not store.job_last_ok(con, f"review:{today.year}"):
        send(review(cfg, con, today))
        store.job_ok(con, f"review:{today.year}")
    store.job_ok(con, "daily")
    send(heartbeat(cfg, con, today))
    return sent


def heartbeat(cfg, con, today):
    code = cfg["fund"]
    nl = store.last_date(con, "nav", "code", code) if code else None
    tl = store.last_date(con, "tri", "name", cfg["index"] + " TRI")
    n = len(store.open_alerts(con))
    navs = store.nav_series(con, code) if code else []
    nav_txt = f"NAV {navs.iloc[-1]:.4f} ({nl})" if code and len(navs) else "no fund chosen yet"
    return A.guard(f"SIP watch {today}: OK - {nav_txt}, TRI {tl or 'n/a'}, open alerts {n}.", "summary")


def disk_job(cfg, con, now=None, send=S.telegram):
    now = now or datetime.now()
    found = A.disk(D.check(cfg["data_paths"]), cfg["alerts"]["disk_min_free"])
    last = store.job_last_ok(con, "daily")
    if last is not None:
        found += A.job_missed("daily", last, now, 26)
    store.job_ok(con, "disk")
    return _send(cfg, con, found, DISK_SCOPE, now, send)


def weekly_data(cfg, con, today):
    st = holding_state(cfg, con)
    tri = store.tri_series(con, cfg["index"] + " TRI")
    s = {"as_of": today, "fund_name": store.scheme_name(con, cfg["fund"]) if cfg["fund"] else None, "exempt": cfg["tax"]["exempt"],
         "next_instalment": next_instalment(cfg, today), "open_alerts": store.open_alerts(con)}
    if st["tx"] and st["last_nav"]:
        inv = sum(t["amount"] for t in st["tx"] if t["units"] > 0) - sum(t["amount"] for t in st["tx"] if t["units"] < 0)
        units = sum(t["units"] for t in st["tx"])
        flows = [(t["date"], -t["amount"] if t["units"] > 0 else t["amount"]) for t in st["tx"]]
        value = units * st["last_nav"]
        flows.append((st["nav"].index[-1].date(), value))
        first = min(t["date"] for t in st["tx"])
        y0 = date(today.year, 1, 1)
        ty = calc.tracking(st["nav"], tri, max(pd.Timestamp(y0), pd.Timestamp(first)))
        ts = calc.tracking(st["nav"], tri, pd.Timestamp(first))
        s.update({"invested": inv, "value": value, "xirr": calc.xirr(flows), "td_ytd": ty["td"] if ty else None,
                  "td_start": ts["td"] if ts else None})
    s["fund_dd"] = calc.drawdown_now(st["nav"]) if len(st["nav"]) else None
    hist = tri[tri.index >= "2006-01-01"]
    if len(hist):
        falls = calc.big_falls(hist, 0.20)
        s["index_falls"] = falls
        if falls:
            w = min(falls, key=lambda f: f[2])
            s["worst_fall"], s["worst_fall_year"] = w[2], w[1].year
    s["lt_realised_fy"] = calc.realised_lt_in_fy(st["realised"], calc.fy_of(today))
    return s


def weekly(cfg, con, now=None, send=S.telegram):
    today = (now or datetime.now()).date()
    send(reports.weekly_summary(weekly_data(cfg, con, today)))
    store.job_ok(con, "weekly")


def harvest(cfg, con, today=None):
    today = today or date.today()
    st = holding_state(cfg, con)
    latest, _, _ = load_facts()
    f = latest.get(cfg["fund"]) or {}
    left = cfg["tax"]["exempt"] - calc.realised_lt_in_fy(st["realised"], calc.fy_of(today))
    if not st["last_nav"]:
        return A.guard(f"TAX HARVEST {today}: no NAV/transactions yet; for your approval: nothing to do.", "harvest")
    plan = calc.harvest_plan(st["lots"], st["last_nav"], today, left, cfg["tax"]["lt_days"],
                             f.get("exit_load_days") or 0, f.get("exit_load_rate") or 0.0)
    return reports.harvest_message(plan, st["last_nav"], today, left, store.scheme_name(con, cfg["fund"]), f.get("exit_load"))


def review(cfg, con, today=None):
    today = today or date.today()
    latest, _, as_of = load_facts()
    f, g = latest.get(cfg["fund"]) or {}, latest.get(cfg["runner_up"]) or {}
    tri = store.tri_series(con, cfg["index"] + " TRI")
    tr = lambda c: calc.tracking(store.nav_series(con, c), tri, pd.Timestamp(today) - pd.DateOffset(months=12)) if c else None  # noqa: E731
    st = holding_state(cfg, con)
    r = {"year": today.year, "fund_name": store.scheme_name(con, cfg["fund"]) if cfg["fund"] else "no fund chosen",
         "ter": f.get("ter"), "runner_name": store.scheme_name(con, cfg["runner_up"]) if cfg["runner_up"] else None,
         "runner_ter": g.get("ter"), "track": tr(cfg["fund"]), "runner_track": tr(cfg["runner_up"]), "facts_as_of": as_of}
    if st["last_nav"] and f.get("ter") is not None and g.get("ter") is not None:
        value = sum(l.units for l in st["lots"]) * st["last_nav"]
        left = cfg["tax"]["exempt"] - calc.realised_lt_in_fy(st["realised"], calc.fy_of(today))
        sc = calc.switch_cost(st["lots"], st["last_nav"], today, f.get("exit_load_rate") or 0.0, f.get("exit_load_days") or 0,
                              cfg["tax"], left)
        save = value * (f["ter"] - g["ter"]) / 100
        r.update({"switch_cost": sc, "value": value, "ter_saving_per_year": save,
                  "breakeven_years": sc["total"] / save if save > 0 else float("inf")})
    return reports.review_message(r)


def backfill(cfg, con, years=3):
    """NAV history per fund house (config sip.amfi_mf_ids: scheme code -> AMFI fund-house id), 90-day windows,
    then the index TRI since April 2005. Polite: one request at a time with a pause."""
    import time
    codes = {c for c in [cfg["fund"], cfg["runner_up"], *cfg["watch"]] if c}
    ids = {int(k): v for k, v in (cfg.get("amfi_mf_ids") or {}).items()}
    groups = {}
    for c in codes:
        groups.setdefault(ids.get(c), set()).add(c)
    end = date.today()
    for mf, cs in groups.items():
        a = end - timedelta(days=365 * years)
        while a < end:
            b = min(end, a + timedelta(days=90))
            n = store.save_nav(con, S.amfi_history(a, b, mf), cs)
            print(f"  NAV fund house {mf or 'all'} {a}..{b}: {n} rows", flush=True)
            a = b + timedelta(days=1)
            time.sleep(1.0)
    s, a = S.nifty_session(), date(2005, 4, 1)
    have = store.last_date(con, "tri", "name", cfg["index"] + " TRI")
    a = have - timedelta(days=10) if have else a
    while a < end:
        b = min(end, a + timedelta(days=360))
        store.save_tri(con, [(n + " TRI", d, v) for n, d, v in S.nifty_tri(cfg["index"], a, b, s)])
        a = b + timedelta(days=1)
    print(f"  TRI to {store.last_date(con, 'tri', 'name', cfg['index'] + ' TRI')}", flush=True)
