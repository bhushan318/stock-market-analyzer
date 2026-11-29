"""Point-in-time quarterly fundamentals from NSE filings (audit round 2, question 9).

Only values as filed, from the filing itself, never restated/aggregator data. Three NSE sources:
  1. corporates-financial-results (2005 -> 2024): list per symbol; "Old" format rows link an HTML page
     (financial_res_*.html: P&L lines, paid-up capital, face value, reserves; no debt);
     "New" format rows (2018 ->) link an XBRL file (P&L; half-years also carry the balance sheet).
  2. integrated-filing-results (2025 ->): XBRL per quarter (Integrated Filing - Financials).
Standalone (non-consolidated), non-cumulative quarterly results only, for one consistent series
(consolidated quarterly numbers do not exist before 2019).
A value is usable from the first decision whose 20:00 IST is at/after the filing timestamp; rows
without a filing timestamp are given period end + 60 days (the legal deadline is 45 days, 60 for Q4).

    python -m trader audit fetch fin_lists     # one list call per symbol (both APIs)
    python -m trader audit fetch fin_details   # one file per needed filing (resumable)
"""

import json
import re
import sqlite3
import time

import numpy as np
import pandas as pd

from .. import ROOT, nse
FIN_DB = ROOT / "data" / "fundamentals.db"  # separate from audit.db so the audit raw cache stays valid

UNITS = {"lakh": 1e5, "lac": 1e5, "crore": 1e7, "million": 1e6, "thousand": 1e3}


def _f(x):
    x = (x or "").replace(",", "").replace("&nbsp;", "").strip()
    if x in ("", "-", "NA", "N.A.") or x.startswith("-999"):
        return None
    try:
        return float(x)
    except ValueError:
        return None


def parse_old_html(text):
    """financial_res_*.html -> {"unit": rupees per unit, "lines": {label: value}} (values in rupees,
    per-share and % lines unscaled)."""
    m = re.search(r"Amount\s*\(\s*Rs\.?\s*in\s*([A-Za-z]+)", text, re.I)
    unit = 1e5
    if m:
        w = m.group(1).lower()
        unit = next((v for k, v in UNITS.items() if w.startswith(k)), 1e5)
    cells = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c)).strip()
             for c in re.findall(r"<td[^>]*>(.*?)(?=<td|</tr|<tr|</table)", text, re.I | re.S)]
    lines = {}
    start = next((k for k, c in enumerate(cells) if c.lower().startswith("description")), None)
    if start is None:
        return {"unit": unit, "lines": lines}
    k = start + 2
    while k + 1 < len(cells):
        lab, val = cells[k], cells[k + 1]
        if lab and not re.fullmatch(r"[-\d.,\s]+", lab):
            v = _f(val)
            per_unit = re.search(r"EPS|\(in Rs\.?\)|Face Value|%|Number of Shares|\(Rs\.?\)", lab, re.I)
            if v is not None:
                lines[lab] = v if per_unit else v * unit
            k += 2
        else:
            k += 1
    return {"unit": unit, "lines": lines}


_CTX = re.compile(r"<xbrli:context\s+id=\"([^\"]+)\">(.*?)</xbrli:context>", re.S)
_FACT = re.compile(r"<([\w-]+):(\w+)\s+([^>]*?)contextRef=\"([^\"]+)\"([^>]*)>([^<]*)</\1:\2>", re.S)


def parse_xbrl(text, frm, to):
    """XBRL instance -> {"dur": {tag: v} for the [frm, to] period, "inst": {tag: v} at `to`, "ytd": ...}
    using only contexts without dimensions. frm/to: 'YYYY-MM-DD'."""
    dur, inst, other = set(), set(), {}
    for cid, body in _CTX.findall(text):
        if "<xbrli:scenario" in body or "<xbrli:segment" in body:
            continue
        s = re.search(r"<xbrli:startDate>([\d-]+)", body)
        e = re.search(r"<xbrli:endDate>([\d-]+)", body)
        ins = re.search(r"<xbrli:instant>([\d-]+)", body)
        if s and e and e.group(1) == to:
            if s.group(1) == frm:
                dur.add(cid)
            else:
                other[cid] = s.group(1)
        elif ins and ins.group(1) == to:
            inst.add(cid)
    defined = set(re.findall(r"<xbrli:context\s+id=\"([^\"]+)\"", text))
    out = {"dur": {}, "inst": {}}
    for _ns, tag, _a, cid, _b, val in _FACT.findall(text):
        v = _f(val)
        if v is None:
            continue
        # some NSE files reference undefined contexts; their convention: OneD = this quarter, OneI = its end
        if cid not in defined and cid in ("OneD", "OneI"):
            (out["dur"] if cid == "OneD" else out["inst"]).setdefault(tag, v)
        elif cid in dur:
            out["dur"].setdefault(tag, v)
        elif cid in inst:
            out["inst"].setdefault(tag, v)
    return out


# ---------------------------------------------------------------- fetch

def _db():
    con = sqlite3.connect(FIN_DB)
    con.execute("""CREATE TABLE IF NOT EXISTS fin_list (src TEXT, seq TEXT, symbol TEXT, frm TEXT, period_end TEXT,
                   consolidated TEXT, cumulative TEXT, period TEXT, bank TEXT, filed TEXT, url TEXT, kind TEXT,
                   PRIMARY KEY (src, seq))""")
    con.execute("CREATE TABLE IF NOT EXISTS fin_list_done (symbol TEXT, src TEXT, n INT, PRIMARY KEY (symbol, src))")
    con.execute("CREATE TABLE IF NOT EXISTS fin_doc (src TEXT, seq TEXT, ok INT, data TEXT, PRIMARY KEY (src, seq))")
    return con


def _dt(s, fmts=("%d-%b-%Y %H:%M:%S", "%d-%b-%Y %H:%M", "%d-%b-%Y")):
    for f in fmts:
        try:
            return pd.to_datetime(s, format=f)
        except (ValueError, TypeError):
            continue
    return None


def list_rows_fr(sym, rows):
    out = []
    for x in rows:
        if (x.get("period") or "") != "Quarterly":
            continue
        frm, to = _dt(x.get("fromDate")), _dt(x.get("toDate"))
        if to is None:
            continue
        filed = _dt(x.get("broadCastDate")) or _dt(x.get("filingDate"))
        xb = x.get("xbrl") or ""
        if xb and not xb.endswith("/-") and xb.endswith(".xml"):
            url, kind = xb, "xbrl"
        elif x.get("resultDetailedDataLink"):
            url, kind = x["resultDetailedDataLink"], "html"
        else:
            url, kind = None, None
        out.append(("fr", str(x.get("seqNumber")), sym, frm.date().isoformat() if frm is not None else None,
                    to.date().isoformat(), x.get("consolidated"), x.get("cumulative"), "Q", x.get("bank"),
                    filed.isoformat() if filed is not None else None, url, kind))
    return out


def quarter_start(to):
    """Quarter end -> first day of that quarter (30 Jun -> 1 Apr; 'to - 3 months + 1 day' gave 31 Mar)."""
    return (pd.Timestamp(to) - pd.offsets.MonthEnd(3) + pd.Timedelta(days=1)).normalize()


def list_rows_if(sym, rows):
    out = []
    for x in rows:
        if "Financials" not in (x.get("type") or "") or not x.get("xbrl") or x["xbrl"].endswith("null"):
            continue
        to = _dt((x.get("qe_Date") or "").title())
        if to is None:
            continue
        frm = quarter_start(to)
        filed = _dt(x.get("broadcast_Date")) or _dt(x.get("creation_Date"))
        cons = "Non-Consolidated" if (x.get("consolidated") or "").lower().startswith("stand") else x.get("consolidated")
        out.append(("if", str(x.get("seq_Id")), sym, frm.date().isoformat(), to.date().isoformat(), cons,
                    x.get("type_Sub"), "Q", None, filed.isoformat() if filed is not None else None, x["xbrl"], "xbrl"))
    return out


def fetch_lists(symbols, recent=None):
    """symbols: iterable; recent: subset also queried in the integrated-filing API (2025 ->)."""
    con, c = _db(), nse.NSEClient(pause=1.0)
    done = {(s, src) for s, src in con.execute("SELECT symbol, src FROM fin_list_done")}
    jobs = [(s, "fr") for s in symbols] + [(s, "if") for s in (recent or [])]
    t0 = time.time()
    for k, (s, src) in enumerate(jobs):
        if (s, src) in done:
            continue
        q = s.replace("&", "%26")
        try:
            if src == "fr":
                d = c.get(f"{nse.WWW}/api/corporates-financial-results?index=equities&symbol={q}&period=Quarterly", api=True).json()
                rows = list_rows_fr(s, d if isinstance(d, list) else [])
            else:
                d = c.get(f"{nse.WWW}/api/integrated-filing-results?index=equities&symbol={q}"
                          f"&type=Integrated%20Filing-%20Financials", api=True).json()
                rows = list_rows_if(s, d.get("data", []) if isinstance(d, dict) else [])
        except Exception as e:  # logged, retried on the next run
            print(f"  {s} {src}: {str(e)[:120]}", flush=True)
            continue
        con.executemany("INSERT OR REPLACE INTO fin_list VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        con.execute("INSERT OR REPLACE INTO fin_list_done VALUES (?,?,?)", (s, src, len(rows)))
        con.commit()
        if k % 50 == 0:
            print(f"  lists {k}/{len(jobs)} {time.time() - t0:.0f}s", flush=True)
    return con


def needed_docs(con, windows):
    """windows: {symbol: (first_needed_period_end, last)} -> standalone non-cumulative rows to download."""
    L = pd.read_sql("SELECT * FROM fin_list WHERE url IS NOT NULL", con)
    L = L[(L.consolidated == "Non-Consolidated") & (L.cumulative.fillna("").str.lower() != "cumulative")]
    L = L[L.symbol.isin(windows)]
    lo = L.symbol.map(lambda s: windows[s][0])
    hi = L.symbol.map(lambda s: windows[s][1])
    L = L[(L.period_end >= lo) & (L.period_end <= hi)]
    # one row per symbol/quarter/source: the latest original filing wins only if no earlier one exists
    L = L.sort_values(["symbol", "period_end", "filed"]).drop_duplicates(["symbol", "period_end", "src"], keep="first")
    done = {(a, b) for a, b in con.execute("SELECT src, seq FROM fin_doc")}
    return L[[(a, b) not in done for a, b in zip(L.src, L.seq)]]


def fetch_details(windows):
    con, c = _db(), nse.NSEClient(pause=1.0)
    todo = needed_docs(con, windows)
    print(f"  {len(todo)} filings to download", flush=True)
    t0 = time.time()
    for k, r in enumerate(todo.itertuples()):
        try:
            text = c.get(r.url).text
            if r.kind == "html":
                data = parse_old_html(text)
            else:
                data = parse_xbrl(text, r.frm, r.period_end)
            ok = 1
        except Exception as e:
            data, ok = {"error": str(e)[:200]}, 0
        con.execute("INSERT OR REPLACE INTO fin_doc VALUES (?,?,?,?)", (r.src, r.seq, ok, json.dumps(data)))
        if k % 25 == 0:
            con.commit()
        if k % 200 == 0:
            el = time.time() - t0
            print(f"  docs {k}/{len(todo)} {el / 60:.0f} min, ~{el / max(k, 1) * (len(todo) - k) / 3600:.1f} h left", flush=True)
    con.commit()


def universe_windows(X):
    """symbol -> (first period end needed, last) = [first day in universe - 15 months, last day in universe]."""
    U = X["universe"]
    out = {}
    cal = X["cal"]
    for s in U.columns[U.any().to_numpy()]:
        idx = np.where(U[s].to_numpy())[0]
        out[s] = ((cal[idx[0]] - pd.DateOffset(months=15)).date().isoformat(), cal[idx[-1]].date().isoformat())
    return out


# ---------------------------------------------------------------- build quarterly table

NP_OLD = [r"^net profit.*for the period", r"^net profit.*after tax", r"^net profit"]
XB_NP = ["ProfitLossForPeriod", "ProfitLossForThePeriod", "ProfitLossForPeriodFromContinuingOperations"]


def _pick(lines, pats):
    for p in pats:
        for k, v in lines.items():
            if re.search(p, k, re.I):
                return v
    return None


def quarter_values(src, kind, data):
    """-> dict np, paidup, face, reserves, equity, debt, assets (rupees; None when not filed)."""
    out = dict.fromkeys(["np", "paidup", "face", "reserves", "equity", "debt", "assets"])
    if kind == "html":
        ln = data.get("lines", {})
        out["np"] = _pick(ln, NP_OLD)
        out["paidup"] = _pick(ln, [r"paid.?up equity"])
        out["face"] = _pick(ln, [r"face value"])
        res = _pick(ln, [r"^reserves"])
        out["reserves"] = res if res else None  # 0.00 = "not reported this quarter"
        return out
    d, i = data.get("dur", {}), data.get("inst", {})
    out["np"] = next((d[t] for t in XB_NP if t in d), None)
    out["paidup"] = d.get("PaidUpValueOfEquityShareCapital", i.get("PaidUpValueOfEquityShareCapital"))
    out["face"] = d.get("FaceValueOfEquityShareCapital", i.get("FaceValueOfEquityShareCapital"))
    out["equity"] = i.get("Equity") or i.get("EquityAttributableToOwnersOfParent")
    if out["equity"] is None and "EquityShareCapital" in i and "OtherEquity" in i:
        out["equity"] = i["EquityShareCapital"] + i["OtherEquity"]
    if out["equity"] is None and "Capital" in i and "ReservesAndSurplus" in i:  # bank format
        out["equity"] = i["Capital"] + i["ReservesAndSurplus"]
    if "BorrowingsCurrent" in i or "BorrowingsNoncurrent" in i:
        out["debt"] = i.get("BorrowingsCurrent", 0.0) + i.get("BorrowingsNoncurrent", 0.0)
    elif "Borrowings" in i:
        out["debt"] = i["Borrowings"]
    out["assets"] = i.get("Assets")
    return out


def load_quarters():
    con = _db()
    L = pd.read_sql("SELECT l.src, l.seq, l.symbol, l.period_end, l.filed, l.kind, l.bank, d.data FROM fin_list l "
                    "JOIN fin_doc d ON d.src = l.src AND d.seq = l.seq WHERE d.ok = 1", con)
    rows = []
    for r in L.itertuples():
        v = quarter_values(r.src, r.kind, json.loads(r.data))
        pe = pd.Timestamp(r.period_end)
        filed = pd.Timestamp(r.filed) if r.filed else pe + pd.Timedelta(days=60)
        rows.append({"symbol": r.symbol, "period_end": pe, "filed": filed, "filed_known": bool(r.filed),
                     "bank": r.bank, "src": r.src, **v})
    Q = pd.DataFrame(rows)
    if len(Q):
        Q = Q.sort_values(["symbol", "period_end", "filed"]).drop_duplicates(["symbol", "period_end"], keep="first")
    return Q


def main(cfg, source):
    from .data import derive, load_raw
    X = derive(cfg, load_raw(cfg), cfg["audit"].get("data_end"))
    win = universe_windows(X)
    recent = [s for s, (a, b) in win.items() if b >= "2024-10-01"]
    print(f"{len(win)} symbols ever in the universe, {len(recent)} in it since Oct 2024", flush=True)
    if source in ("fin", "fin_lists"):
        fetch_lists(sorted(win), sorted(recent))
    if source in ("fin", "fin_details"):
        fetch_details(win)
