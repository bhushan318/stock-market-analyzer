"""Public data sources: AMFI NAV files, niftyindices TRI, Telegram. Every call has a timeout and retries."""

import json
import os
import time
from datetime import date, datetime

import requests

from . import ROOT

UA = "Mozilla/5.0 (X11; Linux aarch64) personal-sip-tracker"
AMFI_DAILY = "https://portal.amfiindia.com/spages/NAVAll.txt"
AMFI_HIST = "https://portal.amfiindia.com/DownloadNAVHistoryReport_Po.aspx?{mf}tp=1&frmdt={a}&todt={b}"
NIFTY = "https://www.niftyindices.com"


def get(url, tries=3, timeout=60, session=None, **kw):
    s = session or requests
    last = None
    for k in range(tries):
        try:
            r = s.get(url, timeout=timeout, headers={"User-Agent": UA}, **kw)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            last = e
            time.sleep(3 * 2 ** k)
    raise RuntimeError(f"GET failed after {tries} tries: {url.split('?')[0]} ({type(last).__name__})")


# ---------------------------------------------------------------- AMFI

def _num(x):
    x = (x or "").strip().replace(",", "")
    try:
        return float(x)
    except ValueError:
        return None


def parse_amfi(text):
    """AMFI NAV text (daily NAVAll.txt, either the 6- or 8-column layout, or the history report) ->
    list of dicts {code, name, isin, plan, option, nav, date}. Columns are found from the header row;
    section titles, AMC names and blank lines are skipped; rows without a numeric NAV are skipped."""
    out, cols = [], None
    for line in text.splitlines():
        line = line.strip().lstrip("﻿")
        if not line or ";" not in line:
            continue
        f = [c.strip() for c in line.split(";")]
        if f[0].lower() == "scheme code":
            low = [c.lower() for c in f]

            def find(*keys):
                for i, c in enumerate(low):
                    if any(k in c for k in keys):
                        return i
                return None
            cols = {"name": find("scheme name", "nav name"), "nav": find("net asset value"), "date": find("date"),
                    "isin": find("isin div payout/ isin growth", "isin div payout/isin growth", "isin growth"),
                    "plan": find("plan"), "option": find("option")}
            continue
        if cols is None or not f[0].isdigit() or len(f) <= max(v for v in cols.values() if v is not None):
            continue
        nav = _num(f[cols["nav"]])
        try:
            d = datetime.strptime(f[cols["date"]], "%d-%b-%Y").date()
        except ValueError:
            continue
        if nav is None:
            continue
        g = lambda k: f[cols[k]] if cols.get(k) is not None else ""  # noqa: E731
        out.append({"code": int(f[0]), "name": g("name"), "isin": g("isin"), "plan": g("plan"), "option": g("option"),
                    "nav": nav, "date": d.isoformat()})
    return out


def amfi_daily():
    return parse_amfi(get(AMFI_DAILY, timeout=90).text)


def amfi_history(a, b, mf=None):
    """NAV history for [a, b]; mf = AMFI fund-house id (much smaller download), None = every scheme."""
    url = AMFI_HIST.format(mf=f"mf={mf}&" if mf else "", a=a.strftime("%d-%b-%Y"), b=b.strftime("%d-%b-%Y"))
    return parse_amfi(get(url, timeout=240).text)


AMFI_TER = ("https://www.amfiindia.com/api/populate-te-rdata-revised?MF_ID={mf}&Month={month}&strCat={cat}&strType=1"
            "&page={page}&pageSize=100")


def amfi_ter(mf_id, month, scheme_name, cats=("50", "52", "104", "101"), pause=2.0):
    """Latest direct-plan total expense ratio (%) of `scheme_name` from AMFI's TER disclosure (the data behind
    amfiindia.com/ter-of-mf-schemes) for `month` ('MM-YYYY'), or None if not found. Rows are daily per scheme."""
    from .alerts import norm_name
    want, hits = norm_name(scheme_name), []
    for cat in cats:
        page = 1
        while True:
            d = get(AMFI_TER.format(mf=mf_id, month=month, cat=cat, page=page), timeout=60).json()
            hits += [r for r in d.get("data") or [] if norm_name(r.get("Scheme_Name")) == want]
            if page >= (d.get("meta") or {}).get("pageCount", 1):
                break
            page += 1
            time.sleep(pause)
        if hits:
            break
    if not hits:
        return None
    r = max(hits, key=lambda x: x.get("TER_Date") or "")
    return {"ter": float(r["D_TER"]), "date": (r.get("TER_Date") or "")[:10], "source": "AMFI TER disclosure (api/populate-te-rdata-revised)"}


# ---------------------------------------------------------------- niftyindices TRI

def nifty_session():
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Referer": f"{NIFTY}/reports/historical-data", "X-Requested-With": "XMLHttpRequest"})
    s.get(f"{NIFTY}/reports/historical-data", timeout=30)
    return s


def parse_tri(rows, name):
    out = []
    for x in rows:
        d = (x.get("Date") or x.get("HistoricalDate") or "").strip()
        v = x.get("TotalReturnsIndex")
        try:
            out.append((name, datetime.strptime(d, "%d %b %Y").date().isoformat(), float(str(v).replace(",", ""))))
        except (ValueError, TypeError):
            continue
    return out


def nifty_tri(name, a, b, session=None, tries=3):
    """Total return index values for [a, b] (call in windows of <= 1 year)."""
    s = session or nifty_session()
    j = "{'name':'%s','startDate':'%s','endDate':'%s','indexName':'%s'}" % (name, a.strftime("%d-%b-%Y"), b.strftime("%d-%b-%Y"), name)
    last = None
    for k in range(tries):
        try:
            r = s.post(f"{NIFTY}/BackPage/getTotalReturnIndexString", data=json.dumps({"cinfo": j}),
                       headers={"Content-Type": "application/json; charset=utf-8"}, timeout=40)
            r.raise_for_status()
            return parse_tri(json.loads(r.text), name)
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3 * 2 ** k)
    raise RuntimeError(f"niftyindices TRI failed for {name} {a}..{b} ({type(last).__name__})")


# ---------------------------------------------------------------- Telegram (same bot as before; token never logged)

def load_env(path=None):
    env = {}
    path = path or ROOT / ".env"
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return {**env, **{k: v for k, v in os.environ.items() if k.startswith("TELEGRAM_")}}


def telegram(text, env=None, tries=3):
    env = env or load_env()
    tok, chat = env.get("TELEGRAM_BOT_TOKEN"), env.get("TELEGRAM_CHAT_ID")
    if not tok or not chat:
        print("(Telegram not configured - printed only)\n" + text)
        return False
    for k in range(tries):
        try:
            for part in [text[i:i + 3900] for i in range(0, len(text), 3900)]:
                r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage", json={"chat_id": chat, "text": part}, timeout=20)
                r.raise_for_status()
            return True
        except requests.RequestException as e:
            print(f"telegram attempt {k + 1} failed: {type(e).__name__}")
            time.sleep(5 * 2 ** k)
    return False


def today():
    return date.today()
