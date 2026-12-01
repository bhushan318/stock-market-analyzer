"""Alert rules (pure). Each rule returns a list of Alert. Telegram gets only these, plus the daily heartbeat and the
weekly summary.

Allowed triggers: data problems, disk problems, missed jobs, missing SIP instalments, fund problems (costs, tracking
vs the runner-up, exit load, scheme changes), the March tax-harvest window, and rebalancing drift (only with 2+ targets).
NOT allowed, by decision (DECISIONS.md section 0 and Q11): any sell / exit / pause / reduce message because of
market levels, falls, moving averages or forecasts. No rule takes market levels as input, and `guard` blocks such
wording in every message except the harvest plan (redeem-and-rebuy for tax, for approval only).
"""

import re
from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np

KINDS = {"data", "disk", "job", "sip", "fund", "harvest", "rebalance"}
_FORBIDDEN = re.compile(r"\b(sell|selling|sold|exit|exiting|pause|pausing|reduce|reducing|stop (?:the |your )?sip|"
                        r"switch out|book(?:ing)? profits?|redeem|redemption|cut|trim|get out|move to cash)\b", re.I)
_ALLOWED_PHRASES = re.compile(r"exit[- ]load|no sell, exit, pause or reduce message|no action needed", re.I)


@dataclass(frozen=True)
class Alert:
    key: str
    kind: str
    text: str


def guard(text, kind):
    """Raise if a message contains market-action wording. Only the harvest plan may say 'redeem'."""
    body = _ALLOWED_PHRASES.sub("", text)
    if kind != "harvest" and _FORBIDDEN.search(body):
        raise ValueError(f"blocked message wording ({kind}): {_FORBIDDEN.search(body).group(0)!r}")
    if kind == "harvest":
        bad = re.search(r"\b(pause|reduce|stop (?:the |your )?sip|exit|move to cash)\b", body, re.I)
        if bad or "approval" not in text.lower():
            raise ValueError("harvest message must be a redeem-and-rebuy plan for approval only")
    return text


def business_days_between(a, b):
    """Weekdays after a up to and including b."""
    n, d = 0, a
    while d < b:
        d += timedelta(days=1)
        n += d.weekday() < 5
    return n


# ---------------------------------------------------------------- data

def stale(label, last_date, today, max_bdays=2):
    if last_date is None:
        return [Alert(f"stale:{label}", "data", f"DATA: no {label} stored yet.")]
    gap = business_days_between(last_date, today) - 1          # the latest expected value is yesterday's
    if gap > max_bdays:
        return [Alert(f"stale:{label}", "data", f"DATA: {label} not updated since {last_date} ({gap} business days).")]
    return []


def fetch_failed(job, error):
    return [Alert(f"fetch:{job}", "data", f"DATA: {job} failed after retries: {error}")] if error else []


def facts_old(as_of, today, max_days=40):
    if as_of is None or (today - as_of).days > max_days:
        return [Alert("facts:age", "data", f"DATA: fund facts (TER, exit load) last refreshed {as_of or 'never'}; "
                      "refresh FUND_SELECTION / sipwatch/fund_facts.yaml from the AMFI/AMC sources.")]
    return []


def job_missed(name, last_ok, now, max_hours, since=None):
    """since: when the tracker started; a job that has never run is only late once max_hours have passed since then."""
    ref = last_ok or since
    if ref is None or (now - ref).total_seconds() > max_hours * 3600:
        return [Alert(f"job:{name}", "job", f"JOB: '{name}' has not completed since {last_ok or 'never'} (expected every "
                      f"{max_hours} h). Check: systemctl --user status sipwatch-{name}.timer")]
    return []


def disk(checks, min_free=0.10):
    """checks: list of {path, exists, writable, read_only, free_share, io_errors}."""
    out = []
    for c in checks:
        p = c["path"]
        if not c.get("exists", True):
            out.append(Alert(f"disk:missing:{p}", "disk", f"DISK: {p} is missing (disk unplugged or not mounted)."))
        elif c.get("read_only") or not c.get("writable", True):
            out.append(Alert(f"disk:ro:{p}", "disk", f"DISK: {p} is READ-ONLY (as on 28 Nov). Check the USB cable/power, "
                             "then: sudo reboot; sudo umount /mnt/sma; sudo e2fsck -f -y /mnt/ehd/pi-data/sma.img; sudo mount /mnt/sma"))
        elif c.get("free_share") is not None and c["free_share"] < min_free:
            out.append(Alert(f"disk:full:{p}", "disk", f"DISK: {p} only {c['free_share']:.0%} free."))
        if c.get("io_errors"):
            out.append(Alert(f"disk:io:{p}", "disk", f"DISK: {c['io_errors']} kernel I/O error lines in the last 24 h "
                             f"(last: {c.get('io_last', '')[:120]}). The disk or its cable may be failing."))
    return out


# ---------------------------------------------------------------- SIP

def expected_instalments(day, start, today):
    """Instalment dates (day of month, clipped to month end) from start up to today."""
    if not day or not start:
        return []
    out, y, m = [], start.year, start.month
    while True:
        last = (date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)).day
        d = date(y, m, min(day, last))
        if d > today:
            return out
        if d >= start:
            out.append(d)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)


def sip_missing(expected, recorded, today, grace=5, code=None):
    """Alert for each expected instalment with no purchase recorded within [date - 3, date + grace] once
    `grace` days have passed (bank holidays / NAV-date shifts are covered by the window)."""
    rec = sorted(recorded)
    out = []
    for d in expected:
        if (today - d).days <= grace:
            continue
        if not any(d - timedelta(days=3) <= r <= d + timedelta(days=grace) for r in rec):
            out.append(Alert(f"sip:{code}:{d}" if code else f"sip:{d}", "sip", f"SIP{f' {code}' if code else ''}: instalment due {d} "
                             f"not recorded within {grace} days. Check the "
                             "mandate/bank debit, then add it to the transactions CSV (or import the CAS)."))
    return out


# ---------------------------------------------------------------- fund

def fund_facts_changes(code, old, new):
    """old/new: dicts with ter, exit_load (text), exit_load_days, name. Only increases in TER alert."""
    out = []
    if old is None or new is None:
        return out
    if new.get("ter") is not None and old.get("ter") is not None and new["ter"] > old["ter"] + 1e-9:
        out.append(Alert(f"fund:ter:{code}:{new['ter']}", "fund", f"FUND {code}: expense ratio up from {old['ter']:.2f}% "
                         f"to {new['ter']:.2f}% ({new.get('as_of')}, {new.get('source', '')})."))
    if (old.get("exit_load") or "") != (new.get("exit_load") or "") and new.get("exit_load"):
        out.append(Alert(f"fund:exitload:{code}:{new['exit_load']}", "fund", f"FUND {code}: exit-load terms changed: "
                         f"'{old.get('exit_load')}' -> '{new['exit_load']}' ({new.get('as_of')})."))
    return out


_PLAN_WORDS = re.compile(r"\b(direct|regular|plan|growth|option|idcw|dividend|payout|reinvestment)\b|[^a-z0-9]", re.I)


def norm_name(name):
    """Scheme name without plan/option words and punctuation (AMFI's daily and history files word them differently)."""
    return _PLAN_WORDS.sub("", (name or "").lower())


def scheme_changes(code, stored_name, today_rows):
    """today_rows: AMFI rows of today's file for this code (empty = scheme missing)."""
    if not today_rows:
        return [Alert(f"fund:missing:{code}", "fund", f"FUND {code}: not in today's AMFI NAV file (merger, wind-up or code "
                      "change?). Check the AMC's notices.")]
    name = today_rows[0]["name"]
    if stored_name and norm_name(name) != norm_name(stored_name):
        return [Alert(f"fund:name:{code}:{name}", "fund", f"FUND {code}: name changed '{stored_name}' -> '{name}' "
                      "(possible merger or scheme change). Check the AMC's notice.")]
    return []


def tracking_vs_runner_up(chosen, runner, margin=0.003, code=None):
    """chosen/runner: tracking() dicts over the same 12 months. Alert when the chosen fund's tracking difference is
    worse than the runner-up's by more than `margin`, or its tracking error is higher by more than `margin`."""
    if not chosen or not runner:
        return []
    out = []
    if runner["td"] - chosen["td"] > margin:
        out.append(Alert(f"fund:td:{code}" if code else "fund:td", "fund", f"FUND{f' {code}' if code else ''}: 12-month tracking difference {chosen['td']:+.2%} vs runner-up "
                         f"{runner['td']:+.2%} (worse by {runner['td'] - chosen['td']:.2%}; threshold {margin:.1%})."))
    if np.isfinite(chosen["te"]) and np.isfinite(runner["te"]) and chosen["te"] - runner["te"] > margin:
        out.append(Alert(f"fund:te:{code}" if code else "fund:te", "fund", f"FUND{f' {code}' if code else ''}: 12-month tracking error {chosen['te']:.2%} vs runner-up {runner['te']:.2%} "
                         f"(higher by {chosen['te'] - runner['te']:.2%})."))
    return out


# ---------------------------------------------------------------- tax harvest window, rebalancing

def harvest_window(today, has_lt_units):
    if today.month == 3 and has_lt_units:
        return [Alert(f"harvest:{today.year}", "harvest", "TAX: the harvest window is open (1-31 March) and units older than "
                      "12 months exist. A redeem-and-rebuy plan for your approval follows (python -m sipwatch harvest). "
                      "Nothing is executed automatically.")]
    return []


def rebalance(drifts):
    return [Alert(f"rebalance:{h}", "rebalance", f"REBALANCE: {h} is {w:.0%} vs target {t:.0%}. Proposal: direct the next "
                  "SIP instalments to the underweight holding until back within 5 points.") for h, w, t in drifts]
