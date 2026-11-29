"""Audit inputs: one aligned daily panel + decision-date signals, each input stamped with when it
became public. Decision time = `decision_hour` (20:00 IST) on the decision date; fills at the next
open (+ delay_days). Availability rules (also tested in AUDIT/01_integrity_tests.md):

  prices, turnover          bhavcopy of day d             -> usable at d's decision (published ~18:00)
  delivery %                MTO / full bhavcopy of day d  -> d
  F&O OI                    F&O bhavcopy of day d         -> d
  F&O ban for trade date d  published the evening before  -> d
  bulk/block deals of day d published after the close     -> from the NEXT session (conservative)
  announcements             timestamp ts                  -> first session whose 20:00 is >= ts
  dividends                 ex-date known in advance      -> cash credited on the ex-date
Symbols in every side table are mapped through NSE's symbol-change file, as in pit.load_panel.

load_raw (slow, cached in data/audit_raw.pkl) reads everything; derive(cfg, raw, end) builds the
strategy inputs from data up to `end` only (the look-ahead test compares derive(end=d) with the
full run on date d).
"""

import pickle
import re
import sqlite3

import numpy as np
import pandas as pd

from .. import ROOT
from ..pit import UNI, apply_symbol_changes, load_panel, load_symbol_changes
from .fetch import connect as audit_connect

# --- veto and promoter-buying rules on announcement category + text (keyword rules; precision
#     is reported in AUDIT/01_integrity_tests.md with samples). Case-insensitive.
VETO_RULES = {
    # "(?<!in )order" drops "in order to"; rules refined after reading samples (2026-11-28), not returns
    "sebi_order": r"\bSEBI\b[^.]{0,80}\b((?<!in )order(?!\s+to\b)|adjudicat|show[- ]cause|penalt|debar|impound)|"
                  r"\b((?<!in )order|show[- ]cause notice|penalty|adjudication)\b[^.]{0,60}\b(passed|issued|imposed)?[^.]{0,20}\bby (the )?SEBI\b|"
                  r"Securities and Exchange Board of India[^.]{0,60}\b((?<!in )order(?!\s+to\b)|show[- ]cause|penalt|debar)",
    "auditor_resign": r"resign\w*[^.]{0,80}\b(statutory )?auditor|\b(statutory )?auditors?\b[^.]{0,80}resign",
    # fraud as an event about the company, not a product ("fraud management") or the SEBI PFUTP regulation title
    "fraud": r"\b(alleg\w*|suspect\w*|detect\w*|committed|perpetrat\w*|instances? of|incidents? of|reported)\b[^.]{0,40}\bfraud\b|"
             r"\bfraud\b[^.]{0,40}\b(alleg\w*|detected|committed|complaint|FIR|investigat\w*|by (the )?(former|erstwhile|ex-))|"
             r"forensic audit|misappropriat|siphon",
    "pledge_increase": r"creation of (a )?pledge|pledge[^.]{0,30}\bcreat|invocation of pledge|pledge[^.]{0,30}invoked|"
                       r"encumbrance[^.]{0,30}\bcreat",
}
PROMOTER_BUY = r"\bpromoter\w*[^.]{0,120}\b(acqui|purchas|bought|buy)|\b(acqui|purchas)\w*[^.]{0,120}\bby (the )?promoter"
PROMOTER_EXCLUDE = r"\b(sale|sold|dispos|pledge|release|encumbr|revocation)\b"
RAW_CACHE = ROOT / "data" / "audit_raw.pkl"
LABELS_CSV = UNI / "sector_labels_audit.csv"   # frozen industry labels (Nifty 500 list 2026-11 + Nifty 200), PC = Pi


def _rename(df, sym="symbol", date="date"):
    p = UNI / "nse_symbol_changes.csv"
    if df.empty:
        return df
    tmp = df.rename(columns={sym: "symbol", date: "date"})
    tmp["date"] = pd.to_datetime(tmp["date"])
    if p.exists():
        tmp = apply_symbol_changes(tmp, load_symbol_changes(p))
    return tmp.rename(columns={"symbol": sym, "date": date})


def match_rules(text, rules=VETO_RULES):
    """-> list of rule names that match (pure; tested)."""
    t = text or ""
    return [k for k, rx in rules.items() if re.search(rx, t, flags=re.I)]


def is_promoter_buy(text):
    t = text or ""
    return bool(re.search(PROMOTER_BUY, t, flags=re.I)) and not re.search(PROMOTER_EXCLUDE, t, flags=re.I)


def parse_dividend(subject):
    """Rupees per share from an NSE corporate-action subject (sum of all dividends named), else 0."""
    s = subject or ""
    i = s.lower().find("divid")
    if i < 0:
        return 0.0
    tot = 0.0
    for part in re.split(r"(?i)(?=\b(?:interim|final|special)?\s*dividend)", s[max(0, i - 12):]):
        if "divid" not in part.lower():
            continue
        m = re.search(r"(?:Rs|Re|INR|₹)\.?\s*-?\s*([\d]+(?:\.\d+)?)", part)
        if m:
            x = m.group(1)
            if len(x) > 1 and x[0] == "0" and "." not in x:  # "Rs.0125" means Rs 0.125 (NSE typing)
                x = "0." + x[1:]
            tot += float(x)
    return tot


def dividend_ok(div_raw, prev_close_raw, open_raw, split_day):
    """Credit a dividend only if it is plausible. A dividend >= 10% of the price must show up as an
    ex-date opening drop of at least half its size (else it is an NSE data error, e.g. AURUM
    'Rs 974' on a Rs 12 stock). On a day already treated as a split (giant special dividends gap
    the price down past the split threshold), the price adjustment already pays the holder."""
    if split_day or not (prev_close_raw > 0) or div_raw >= prev_close_raw:
        return False
    if div_raw < 0.10 * prev_close_raw:
        return True
    return open_raw == open_raw and (prev_close_raw - open_raw) >= 0.5 * div_raw


def session_index(cal, ts, hour):
    """For timestamps ts -> index of the first session whose decision time (date + hour) is >= ts."""
    cut = cal + pd.Timedelta(hours=hour)
    return np.searchsorted(cut.values, pd.DatetimeIndex(ts).values, side="left")


def decision_dates(cal, how="monthly"):
    s = pd.Series(np.arange(len(cal)), index=cal)
    if how == "weekly":
        g = s.groupby([cal.isocalendar().year.values, cal.isocalendar().week.values])
    else:
        g = s.groupby([cal.year, cal.month])
    return np.sort(g.max().values)


def _fno_frame():
    """Futures OI per stock: data/fno.db (PC history) or the Pi's market.db fno_daily (extra collector)."""
    for db in (ROOT / "data" / "fno.db", ROOT / "data" / "market.db"):
        if db.exists():
            con = sqlite3.connect(db)
            if con.execute("SELECT 1 FROM sqlite_master WHERE name='fno_daily'").fetchone():
                return pd.read_sql("SELECT date, symbol, fut_oi FROM fno_daily WHERE kind='stock'", con)
    return pd.DataFrame(columns=["date", "symbol", "fut_oi"])


def load_raw(cfg, start="2005-01-01", use_cache=True):
    """Slow part (~10 min): panel + side tables, symbols renamed. Cached in data/audit_raw.pkl and
    rebuilt when any source DB is newer than the cache. use_cache=False with a recent `start` is the
    live (Pi) path: same tables, recent window only, history.db not needed from 2020 on."""
    srcs = [ROOT / "data" / f for f in ("history.db", "market.db", "fno.db", "audit.db")]
    if use_cache and RAW_CACHE.exists() and RAW_CACHE.stat().st_mtime > max(x.stat().st_mtime for x in srcs if x.exists()):
        print("Loading cached audit inputs ...", flush=True)
        return pickle.load(open(RAW_CACHE, "rb"))
    a = cfg["audit"]
    print(f"Loading panel {start} -> latest ...", flush=True)
    dbs = [ROOT / "data" / "history.db"] if start < "2020-01-01" else []
    p = load_panel(db=dbs + [ROOT / "data" / "market.db"], start=start)
    u = a["universe"]
    med_rank = p["TO"].fillna(0).rolling(u["rank_window"], min_periods=u["rank_window"] // 2).median()
    # symbols ever inside the top 1.5 x N by turnover: a superset of every day's universe (a stock
    # ranked <= N among all symbols is ranked <= N among this superset as well)
    ever = (med_rank.rank(axis=1, ascending=False, method="first") <= u["top"] * 1.5).any()
    syms = ever[ever].index
    raw = {"cal": p["cal"], "syms": syms, "events": p["events"], "delisted": p["delisted"]}
    for k in ("O", "H", "L", "C", "TO", "DELIV", "M"):
        raw[k] = p[k][syms]
    del p
    con = audit_connect()
    keep = set(syms)
    print("  side tables ...", flush=True)
    mto = _rename(pd.read_sql("SELECT date, symbol, deliv_pct FROM deliv WHERE series='EQ'", con))
    raw["mto"] = mto[mto.symbol.isin(keep)]
    fo = _rename(_fno_frame())
    raw["fo"] = fo[fo.symbol.isin(keep)]
    raw["fno_dates"] = sorted(pd.to_datetime(fo["date"]).unique())
    raw["ban"] = _rename(pd.read_sql("SELECT date, symbol FROM fo_ban", con))
    raw["deals"] = _rename(pd.read_sql("SELECT date, kind, symbol, client, side, qty, price FROM deals_hist WHERE side='BUY'", con))
    side0 = (pd.Timestamp(start) - pd.Timedelta(days=400)).date().isoformat()  # side tables: window + 400 days
    ann = pd.read_sql("SELECT ts, symbol, category, text FROM ann_hist WHERE ts >= ?", con, params=(side0,))
    ann["ts"] = pd.to_datetime(ann["ts"], errors="coerce")
    ann = ann.dropna(subset=["ts"])
    ann["date"] = ann["ts"].dt.normalize()
    ann = _rename(ann)
    raw["ann_count"] = len(ann)
    ann = ann[ann.symbol.isin(keep)].copy()
    blob = ann["category"].fillna("") + ". " + ann["text"].fillna("")
    ann["veto"] = blob.map(lambda t: ",".join(match_rules(t)))
    ann["prom"] = blob.map(is_promoter_buy)
    ann["blob"] = blob.str[:300]
    raw["ann"] = ann[(ann.veto != "") | ann.prom].drop(columns=["text"])
    ca = pd.read_sql("SELECT symbol, ex_date, subject FROM corp_actions", con).rename(columns={"ex_date": "date"})
    raw["ca"] = _rename(ca)
    raw["ih"] = pd.read_sql("SELECT name, date, close, tri FROM index_hist", con, parse_dates=["date"])
    lab = {}
    n500 = UNI / "nifty500_2026-11.csv"
    if LABELS_CSV.exists():
        lab = dict(pd.read_csv(LABELS_CSV).itertuples(index=False, name=None))
    elif n500.exists():
        lab.update({r.Symbol.strip(): r.Industry for r in pd.read_csv(n500).itertuples()})
    for s_, ind in con.execute("SELECT symbol, industry FROM lists WHERE list='nifty200' AND industry IS NOT NULL"):
        lab.setdefault(s_, ind)
    raw["labels"] = lab
    if use_cache:
        pickle.dump(raw, open(RAW_CACHE, "wb"), protocol=pickle.HIGHEST_PROTOCOL)
    return raw


def load_inputs(cfg, start="2005-01-01", end=None, raw=None):
    return derive(cfg, raw or load_raw(cfg, start), end)


def derive(cfg, raw, end=None):
    a = cfg["audit"]
    cal, syms = raw["cal"], raw["syms"]
    if end is not None:
        cal = cal[cal <= pd.Timestamp(end)]
    T = len(cal)
    O, H, L, C, TO, M = (raw[k].iloc[:T] for k in ("O", "H", "L", "C", "TO", "M"))
    Craw = C / M
    u = a["universe"]
    med = TO.fillna(0).rolling(u["rank_window"], min_periods=u["rank_window"] // 2).median().where(C.notna())
    rank = med.rank(axis=1, ascending=False, method="first")
    val60 = TO.rolling(u["value_window"], min_periods=int(u["value_window"] * 0.75)).median()
    universe = (rank <= u["top"]) & (val60 >= u["min_value_cr"]) & (Craw >= u["min_price"])
    col = {s: k for k, s in enumerate(syms)}
    endts = cal[-1]

    D = raw["DELIV"].iloc[:T].copy()
    mto = raw["mto"]
    if len(mto):
        mt = mto[mto.date <= endts].drop_duplicates(["date", "symbol"]).pivot(index="date", columns="symbol", values="deliv_pct")
        D = D.where(D.notna(), mt.reindex(index=cal, columns=syms))

    fo = raw["fo"]
    fo = fo[fo.date <= endts].drop_duplicates(["date", "symbol"])
    FOI = fo.pivot(index="date", columns="symbol", values="fut_oi").reindex(index=cal, columns=syms) / M
    is_fno = FOI.notna() & (FOI > 0)

    def mark(df, shift_next=False):
        out = np.zeros((T, len(syms)), bool)
        if len(df) == 0:
            return out
        side = "right" if shift_next else "left"
        ii = np.searchsorted(cal.values, df["date"].values, side=side)
        for i, s_, d_ in zip(ii, df["symbol"], df["date"]):
            if i < T and s_ in col and (shift_next or cal[i] == d_):
                out[i, col[s_]] = True
        return out
    BAN = mark(raw["ban"])
    DEAL = mark(raw["deals"], shift_next=True)  # deals of day d are known from the next session

    VETO = np.zeros((T, len(syms)), bool)
    PROM = np.zeros((T, len(syms)), bool)
    veto_log = []
    ann = raw["ann"]
    if len(ann):
        idx = session_index(cal, ann["ts"], a["decision_hour"])
        for i, s_, v, pr, ts, b in zip(idx, ann.symbol, ann.veto, ann.prom, ann.ts, ann.blob):
            if i >= T:
                continue
            if v:
                VETO[i, col[s_]] = True
                veto_log.append((cal[i], s_, v, ts, b))
            if pr:
                PROM[i, col[s_]] = True

    split_day = mark(raw["events"][["date", "symbol"]])
    DIV = np.zeros((T, len(syms)))
    ca = raw["ca"].copy()
    ca["rs"] = ca["subject"].map(parse_dividend)
    ca = ca[(ca.rs > 0) & ca.symbol.isin(col)]
    ix = np.searchsorted(cal.values, ca["date"].values, side="left")
    Mv = M.to_numpy()
    Cr, Or = Craw.to_numpy(), (O / M).to_numpy()
    div_rejected = []
    for i, s_, rs, d_ in zip(ix, ca["symbol"], ca["rs"], ca["date"]):
        if i >= T or i == 0:
            continue
        j = col[s_]
        prev = Cr[i - 1, j] if Cr[i - 1, j] == Cr[i - 1, j] else np.nan
        if dividend_ok(rs, prev, Or[i, j], split_day[i, j]):
            DIV[i, j] += rs * Mv[i, j]
        elif rs >= 0.10 * (prev if prev == prev else 0):
            div_rejected.append((d_.date(), s_, rs, prev, Or[i, j], bool(split_day[i, j])))

    mv = C / C.shift(1) - 1
    locked = ((H == L) & H.notna()).to_numpy() & ~split_day
    LOCK_UP = locked & (mv >= a["circuit_min_move"]).to_numpy()
    LOCK_DN = locked & (mv <= -a["circuit_min_move"]).to_numpy()

    sector = np.array([raw["labels"].get(s_) for s_ in syms], dtype=object)
    ih = raw["ih"]

    def series(name, c_):
        s_ = ih[ih.name == name].set_index("date")[c_].dropna().sort_index()
        return s_.reindex(cal.union(s_.index)).ffill().reindex(cal)
    n5 = series("NIFTY 500", "close")
    tri = {"Nifty 500 TRI": series("NIFTY 500", "tri"), "Nifty500 Momentum 50 TRI": series("NIFTY500 MOMENTUM 50", "tri")}
    return {"cal": cal, "syms": syms, "O": O.to_numpy(), "H": H.to_numpy(), "L": L.to_numpy(), "C": C.to_numpy(),
            "Cdf": C, "Craw": Craw.to_numpy(), "M": Mv, "TO": TO, "universe": universe, "DELIV": D,
            "FOI": FOI, "is_fno": is_fno, "BAN": BAN, "DEAL": DEAL, "PROM": PROM,
            "VETO": VETO, "veto_log": veto_log, "DIV": DIV, "LOCK_UP": LOCK_UP, "LOCK_DN": LOCK_DN,
            "sector": sector, "n5": n5, "tri": tri, "events": raw["events"], "delisted": raw["delisted"],
            "ca": raw["ca"], "fno_dates": raw["fno_dates"], "ann_count": raw["ann_count"], "div_rejected": div_rejected}
