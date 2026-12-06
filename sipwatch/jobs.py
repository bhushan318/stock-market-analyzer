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

def funds(cfg):
    """The SIP's funds: cfg['funds'] (several, each with its own index and runner-up) or the single cfg['fund']."""
    fl = cfg.get("funds") or []
    if fl:
        return [{"code": int(f["code"]), "name": f.get("name"), "index": f.get("index") or cfg["index"],
                 "runner_up": int(f["runner_up"]) if f.get("runner_up") else None, "weight": float(f.get("weight", 1.0))}
                for f in fl]
    return [{"code": cfg["fund"], "name": None, "index": cfg["index"], "runner_up": cfg["runner_up"], "weight": 1.0}] \
        if cfg.get("fund") else []


def indices(cfg):
    return list(dict.fromkeys([f["index"] for f in funds(cfg)] or [cfg["index"]]))


def all_codes(cfg):
    return [c for c in dict.fromkeys([x for f in funds(cfg) for x in (f["code"], f["runner_up"])] + list(cfg["watch"])) if c]


def targets(cfg):
    """Rebalancing targets {code: weight}: cfg['targets'] if set, else the funds' weights (2+ funds only)."""
    if cfg.get("targets"):
        return cfg["targets"]
    fl = funds(cfg)
    return {f["code"]: f["weight"] for f in fl} if len(fl) >= 2 else {}


def holding_state(cfg, con, on=None, code=None):
    code = code or cfg["fund"]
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
    found, codes = [], all_codes(cfg)
    F = funds(cfg)
    mine = [c for c in dict.fromkeys(x for f in F for x in (f["code"], f["runner_up"])) if c]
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
            for ix in indices(cfg):
                last = store.last_date(con, "tri", "name", ix + " TRI") or today - timedelta(days=30)
                store.save_tri(con, [(n + " TRI", d, v) for n, d, v in S.nifty_tri(ix, last - timedelta(days=10), today)])
            store.job_ok(con, "tri")
        except Exception as e:  # noqa: BLE001
            store.job_error(con, "tri", str(e))
            found += A.fetch_failed("niftyindices TRI", str(e)[:200])
    for code in mine:
        if rows:
            found += A.scheme_changes(code, store.scheme_name(con, code), [r for r in rows if r["code"] == code])
        found += A.stale(f"NAV {code}", store.last_date(con, "nav", "code", code), today, cfg["alerts"]["stale_business_days"])
    for ix in indices(cfg):
        found += A.stale(f"{ix} TRI", store.last_date(con, "tri", "name", ix + " TRI"), today, cfg["alerts"]["stale_business_days"])
    latest, prev, as_of = load_facts()
    found += A.facts_old(as_of, today, cfg["alerts"]["facts_max_age_days"])
    for code in mine:
        new, seen = latest.get(code), store.facts_seen(con, code) or prev.get(code)
        found += A.fund_facts_changes(code, seen, new)
        if new:
            store.set_facts_seen(con, code, new)
    ids = {int(k): v for k, v in (cfg.get("amfi_mf_ids") or {}).items()}
    if fetch and (today.weekday() == 0 or not store.job_last_ok(con, "ter")):      # TER: Mondays (and the first run)
        try:
            for code in [c for c in mine if c in ids]:
                t = S.amfi_ter(ids[code], f"{today:%m-%Y}", store.scheme_name(con, code) or "")
                if t:
                    old = store.facts_seen(con, -code)
                    found += A.fund_facts_changes(code, old, {**t, "as_of": t["date"]})
                    store.set_facts_seen(con, -code, {**t, "as_of": t["date"]})
            store.job_ok(con, "ter")
        except Exception as e:  # noqa: BLE001
            store.job_error(con, "ter", str(e))
            found += A.fetch_failed("AMFI TER", str(e)[:200])
    multi = len(F) > 1
    for f in F:
        if not f["runner_up"]:
            continue
        tri = store.tri_series(con, f["index"] + " TRI")
        a, b = store.nav_series(con, f["code"]), store.nav_series(con, f["runner_up"])
        if len(a) and len(b) and len(tri):
            end = min(a.index[-1], b.index[-1], tri.index[-1])
            start = end - pd.DateOffset(months=12)
            if a.index[0] <= start + pd.Timedelta(days=7) and b.index[0] <= start + pd.Timedelta(days=7):
                found += A.tracking_vs_runner_up(calc.tracking(a, tri, start, end), calc.tracking(b, tri, start, end),
                                                 cfg["alerts"]["track_margin"], code=f["code"] if multi else None)
    states = {f["code"]: holding_state(cfg, con, code=f["code"]) for f in F}
    ins = cfg["instalment"]
    if ins.get("day") and ins.get("start"):
        exp = A.expected_instalments(ins["day"], date.fromisoformat(str(ins["start"])), today)
        for f in F:
            rec = [date.fromisoformat(t["date"]) for t in states[f["code"]]["tx"] if t["units"] > 0]
            found += A.sip_missing(exp, rec, today, cfg["alerts"]["sip_grace_days"], code=f["code"] if multi else None)
    has_lt = any((today - l.date).days > cfg["tax"]["lt_days"] for st in states.values() for l in st["lots"])
    hw = A.harvest_window(today, has_lt)
    found += hw
    if store.job_last_ok(con, "started") is None:
        store.job_ok(con, "started")                         # first run of this check: count missed jobs from now
    started = store.job_last_ok(con, "started")
    found += A.job_missed("weekly", store.job_last_ok(con, "weekly"), now, 8 * 24, since=started)
    found += A.job_missed("disk", store.job_last_ok(con, "disk"), now, 2, since=started)
    tg = targets(cfg)
    if len(tg) >= 2 and not store.job_last_ok(con, f"rebalance:{today:%Y-%m}"):
        name = lambda c: fund_label(con, F, c)  # noqa: E731
        vals = {name(c): holding_value(states.get(c) or holding_state(cfg, con, code=c)) for c in tg}
        found += A.rebalance(calc.drift(vals, {name(c): w for c, w in tg.items()}))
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


def fund_label(con, F, code):
    f = next((x for x in F if x["code"] == code), {})
    return f.get("name") or store.scheme_name(con, code) or str(code)


def holding_value(st):
    return sum(l.units for l in st["lots"]) * st["last_nav"] if st["lots"] and st["last_nav"] else 0.0


def heartbeat(cfg, con, today):
    F = funds(cfg)
    n = len(store.open_alerts(con))
    if not F:
        tl = store.last_date(con, "tri", "name", cfg["index"] + " TRI")
        return A.guard(f"SIP watch {today}: OK - no fund chosen yet, TRI {tl or 'n/a'}, open alerts {n}.", "summary")
    parts = []
    for f in F:
        navs = store.nav_series(con, f["code"])
        nl = store.last_date(con, "nav", "code", f["code"])
        parts.append(f"{f['code']} NAV {navs.iloc[-1]:.4f} ({nl})" if len(navs) else f"{f['code']} NAV n/a")
    tl = ", ".join(f"{ix} {store.last_date(con, 'tri', 'name', ix + ' TRI') or 'n/a'}" for ix in indices(cfg))
    return A.guard(f"SIP watch {today}: OK - {'; '.join(parts)}; TRI {tl}; open alerts {n}.", "summary")


def disk_job(cfg, con, now=None, send=S.telegram):
    now = now or datetime.now()
    for point, ok, msg in D.remount(cfg.get("remount") or []):     # disk replugged: bring the data image back first
        send(f"DISK: {point} was not mounted; the disk is back and it was remounted automatically at {now:%d %b %H:%M}. "
             f"Jobs that ran while it was missing may need a catch-up." if ok else
             f"DISK: {point} is not mounted and the automatic remount failed: {msg}. Run: sudo mount {point}")
    found = A.disk(D.check(cfg["data_paths"]), cfg["alerts"]["disk_min_free"])
    last = store.job_last_ok(con, "daily")
    if last is not None:
        found += A.job_missed("daily", last, now, 26)
    store.job_ok(con, "disk")
    return _send(cfg, con, found, DISK_SCOPE, now, send)


def _fund_summary(st, tri, today):
    """One fund's money and tracking figures (None when there are no transactions or NAVs)."""
    if not (st["tx"] and st["last_nav"]):
        return None
    inv = sum(t["amount"] for t in st["tx"] if t["units"] > 0) - sum(t["amount"] for t in st["tx"] if t["units"] < 0)
    units = sum(t["units"] for t in st["tx"])
    flows = [(t["date"], -t["amount"] if t["units"] > 0 else t["amount"]) for t in st["tx"]]
    first = min(t["date"] for t in st["tx"])
    ty = calc.tracking(st["nav"], tri, max(pd.Timestamp(date(today.year, 1, 1)), pd.Timestamp(first)))
    ts = calc.tracking(st["nav"], tri, pd.Timestamp(first))
    return {"invested": inv, "value": units * st["last_nav"], "flows": flows, "last_date": st["nav"].index[-1].date(),
            "td_ytd": ty["td"] if ty else None, "td_start": ts["td"] if ts else None}


def weekly_data(cfg, con, today):
    F = funds(cfg) or [{"code": None, "name": None, "index": cfg["index"], "runner_up": None, "weight": 1.0}]
    s = {"as_of": today, "exempt": cfg["tax"]["exempt"], "next_instalment": next_instalment(cfg, today),
         "open_alerts": store.open_alerts(con)}
    names = [fund_label(con, F, f["code"]) for f in F if f["code"]]
    s["fund_name"] = " + ".join(names) if names else None
    per, flows, last_dates, dds, lt = [], [], [], [], 0.0
    s["fund_dd"] = None
    empty = {"tx": [], "last_nav": None, "nav": pd.Series(dtype=float), "realised": [], "lots": []}
    for f in F:
        st = holding_state(cfg, con, code=f["code"]) if f["code"] else empty
        tri = store.tri_series(con, f["index"] + " TRI")
        fs = _fund_summary(st, tri, today)
        if fs:
            per.append({"name": fund_label(con, F, f["code"]), "index": f["index"], **fs})
            flows += fs["flows"]
            last_dates.append(fs["last_date"])
        if len(st["nav"]):
            dds.append((calc.drawdown_now(st["nav"]), fund_label(con, F, f["code"])))
        lt += calc.realised_lt_in_fy(st["realised"], calc.fy_of(today))
    if per:
        value = sum(p["value"] for p in per)
        s.update({"invested": sum(p["invested"] for p in per), "value": value,
                  "xirr": calc.xirr(flows + [(max(last_dates), value)])})
        if len(F) == 1:
            s.update({"td_ytd": per[0]["td_ytd"], "td_start": per[0]["td_start"]})
        else:
            s["per_fund"] = [{k: p[k] for k in ("name", "index", "invested", "value", "td_ytd", "td_start")} for p in per]
    if dds:
        s["fund_dd"], name = min(dds)
        if len(F) > 1:
            s["fund_dd_name"] = name
    tri0 = store.tri_series(con, cfg["index"] + " TRI")
    hist = tri0[tri0.index >= "2006-01-01"]
    if len(hist):
        falls = calc.big_falls(hist, 0.20)
        s["index_falls"] = falls
        if falls:
            w = min(falls, key=lambda f: f[2])
            s["worst_fall"], s["worst_fall_year"] = w[2], w[1].year
    s["lt_realised_fy"] = lt
    return s


def weekly(cfg, con, now=None, send=S.telegram):
    today = (now or datetime.now()).date()
    send(reports.weekly_summary(weekly_data(cfg, con, today)))
    store.job_ok(con, "weekly")


def harvest(cfg, con, today=None):
    """March plan per fund; the Rs 1.25 lakh long-term exemption is shared across all funds (one FY limit)."""
    today = today or date.today()
    latest, _, _ = load_facts()
    F = funds(cfg)
    if not F:
        return A.guard(f"TAX HARVEST {today}: no fund chosen; for your approval: nothing to do.", "harvest")
    states = {f["code"]: holding_state(cfg, con, code=f["code"]) for f in F}
    left = cfg["tax"]["exempt"] - sum(calc.realised_lt_in_fy(st["realised"], calc.fy_of(today)) for st in states.values())
    msgs = []
    for f in F:
        st, fx = states[f["code"]], latest.get(f["code"]) or {}
        if not st["last_nav"]:
            msgs.append(A.guard(f"TAX HARVEST {today} for {fund_label(con, F, f['code'])}: no NAV/transactions yet; "
                                "for your approval: nothing to do.", "harvest"))
            continue
        plan = calc.harvest_plan(st["lots"], st["last_nav"], today, left, cfg["tax"]["lt_days"],
                                 fx.get("exit_load_days") or 0, fx.get("exit_load_rate") or 0.0)
        msgs.append(reports.harvest_message(plan, st["last_nav"], today, left, fund_label(con, F, f["code"]), fx.get("exit_load")))
        left -= plan["gain"]
    return "\n\n".join(msgs)


def review(cfg, con, today=None):
    """April cost check per fund vs its own runner-up and index."""
    today = today or date.today()
    latest, _, as_of = load_facts()
    F = funds(cfg)
    if not F:
        return reports.review_message({"year": today.year, "fund_name": "no fund chosen", "ter": None, "facts_as_of": as_of})
    out = []
    for fd in F:
        f, g = latest.get(fd["code"]) or {}, latest.get(fd["runner_up"]) or {}
        tri = store.tri_series(con, fd["index"] + " TRI")
        start = pd.Timestamp(today) - pd.DateOffset(months=12)
        tr = lambda c: calc.tracking(store.nav_series(con, c), tri, start) if c else None  # noqa: E731
        st = holding_state(cfg, con, code=fd["code"])
        r = {"year": today.year, "fund_name": fund_label(con, F, fd["code"]), "ter": f.get("ter"),
             "runner_name": store.scheme_name(con, fd["runner_up"]) if fd["runner_up"] else None,
             "runner_ter": g.get("ter"), "track": tr(fd["code"]), "runner_track": tr(fd["runner_up"]), "facts_as_of": as_of}
        if st["last_nav"] and f.get("ter") is not None and g.get("ter") is not None:
            value = holding_value(st)
            left = cfg["tax"]["exempt"] - calc.realised_lt_in_fy(st["realised"], calc.fy_of(today))
            sc = calc.switch_cost(st["lots"], st["last_nav"], today, f.get("exit_load_rate") or 0.0,
                                  f.get("exit_load_days") or 0, cfg["tax"], left)
            save = value * (f["ter"] - g["ter"]) / 100
            r.update({"switch_cost": sc, "value": value, "ter_saving_per_year": save,
                      "breakeven_years": sc["total"] / save if save > 0 else float("inf")})
        out.append(reports.review_message(r))
    return "\n\n".join(out)


def backfill(cfg, con, years=3):
    """NAV history per fund house (config sip.amfi_mf_ids: scheme code -> AMFI fund-house id), 90-day windows,
    then the index TRI since April 2005. Polite: one request at a time with a pause."""
    import time
    codes = set(all_codes(cfg))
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
    s = S.nifty_session()
    for ix in indices(cfg):
        have = store.last_date(con, "tri", "name", ix + " TRI")
        a = have - timedelta(days=10) if have else date(2005, 4, 1)
        while a < end:
            b = min(end, a + timedelta(days=360))
            store.save_tri(con, [(n + " TRI", d, v) for n, d, v in S.nifty_tri(ix, a, b, s)])
            a = b + timedelta(days=1)
        print(f"  {ix} TRI to {store.last_date(con, 'tri', 'name', ix + ' TRI')}", flush=True)
