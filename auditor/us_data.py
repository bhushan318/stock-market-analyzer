"""US data for the SIP test (AUDIT/us_mix): Yahoo daily closes -> data/us_prices.csv (gitignored)."""

import time

import pandas as pd

from . import ROOT

CSV = ROOT / "data" / "us_prices.csv"
TICKERS = {"SP500TR": "^SP500TR", "USDINR": "INR=X", "QQQ": "QQQ", "MTUM": "MTUM"}


def fetch(start="2004-01-01", retries=3):
    import yfinance as yf
    out = {}
    for name, t in TICKERS.items():
        for k in range(retries):
            try:
                df = yf.download(t, start=start, auto_adjust=True, progress=False, threads=False, timeout=30)
                s = df["Close"].squeeze().dropna()
                if len(s) > 100:
                    out[name] = s
                    break
            except Exception as e:   # network / Yahoo hiccup
                print(f"  {t}: {e}", flush=True)
            time.sleep(2 * (k + 1))
        else:
            raise RuntimeError(f"download failed: {t}")
    P = pd.DataFrame(out)
    P.index = pd.to_datetime(P.index).tz_localize(None)
    P.index.name = "date"
    CSV.parent.mkdir(parents=True, exist_ok=True)
    P.to_csv(CSV)
    return P


def clean_fx(s, max_jump=0.04):
    """Drop USD/INR prints that jump > max_jump from both neighbours (Yahoo bad ticks), then forward-fill."""
    s = s.dropna()
    prev, nxt = s.shift(1), s.shift(-1)
    bad = ((s / prev - 1).abs() > max_jump) & ((s / nxt - 1).abs() > max_jump)
    return s[~bad], s[bad]


def load():
    return pd.read_csv(CSV, index_col="date", parse_dates=True)
