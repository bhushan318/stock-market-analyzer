"""Owner's SIP transactions: CSV (date, amount, units, nav) and CAMS/KFintech CAS PDF. Kept local only.

Units are positive for purchases and negative for redemptions (an amount in brackets or a "redemption" type
also marks a redemption). Stamp duty / STT / tax lines in a CAS carry no units and are skipped (they are
already inside the purchase amount)."""

import csv
import re
from datetime import datetime

DATE_FMTS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d %b %Y", "%d-%B-%Y")


def parse_date(s):
    s = s.strip()
    for f in DATE_FMTS:
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    raise ValueError(f"unrecognised date: {s!r}")


def num(s):
    s = str(s).strip().replace(",", "").replace("₹", "").replace("INR", "").strip()
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    v = float(s)
    return -v if neg else v


def parse_csv(path_or_lines, default_code=None, tolerance=0.01):
    """-> list of dicts {date, code, amount, units, nav, kind, source}. Required columns: date, amount, units, nav.
    Optional: code (scheme code) / isin, type. Each row is checked: |amount - units x nav| <= 1% of amount
    (purchases include 0.005% stamp duty). Raises ValueError naming the bad row."""
    lines = open(path_or_lines, encoding="utf-8-sig").read().splitlines() if isinstance(path_or_lines, str) else path_or_lines
    rd = csv.DictReader(lines)
    need = {"date", "amount", "units", "nav"}
    hdr = {h.strip().lower() for h in (rd.fieldnames or [])}
    if not need <= hdr:
        raise ValueError(f"CSV needs columns {sorted(need)}; found {sorted(hdr)}")
    out = []
    for k, row in enumerate(rd, start=2):
        r = {key.strip().lower(): (v or "").strip() for key, v in row.items() if key}
        if not any(r.values()):
            continue
        try:
            d, amt, units, nav = parse_date(r["date"]), abs(num(r["amount"])), num(r["units"]), num(r["nav"])
        except (ValueError, KeyError) as e:
            raise ValueError(f"row {k}: {e}") from None
        kind = (r.get("type") or "").lower()
        if units > 0 and ("redemp" in kind or "sell" in kind or "switch out" in kind):
            units = -units
        if nav <= 0 or units == 0:
            raise ValueError(f"row {k}: units and NAV must be non-zero")
        if abs(amt - abs(units) * nav) > tolerance * max(amt, 1.0):
            raise ValueError(f"row {k}: amount {amt:.2f} != units x NAV {abs(units) * nav:.2f}")
        code = r.get("code") or r.get("scheme_code") or default_code
        out.append({"date": d.isoformat(), "code": int(code) if code else None, "isin": r.get("isin") or None,
                    "amount": amt, "units": units, "nav": nav, "kind": "redemption" if units < 0 else "purchase", "source": "csv"})
    return out


# ---------------------------------------------------------------- CAS (CAMS / KFintech consolidated account statement)

_ISIN = re.compile(r"ISIN\s*:\s*(INF[0-9A-Z]{9})")
_NUM = r"\(?-?[\d,]+\.\d+\)?"
_TXN = re.compile(rf"^(\d{{2}}-[A-Za-z]{{3}}-\d{{4}})\s+(.+?)\s+({_NUM})\s+({_NUM})\s+({_NUM})\s+({_NUM})\s*$")
_SKIP = re.compile(r"stamp duty|stt paid|tds|\*\*\*", re.I)


def parse_cas_text(text, isins=None):
    """Text of a CAS -> transactions of the schemes whose ISIN is in `isins` (all when None).
    Transaction line: date, description, amount, units, NAV, unit balance (brackets = negative)."""
    out, cur = [], None
    for raw in text.splitlines():
        line = " ".join(raw.split())
        m = _ISIN.search(line)
        if m:
            cur = m.group(1)
            continue
        if cur is None or (isins and cur not in isins) or _SKIP.search(line):
            continue
        t = _TXN.match(line)
        if not t:
            continue
        d, desc, amt, units, nav, _bal = t.groups()
        units_v = num(units)
        if "redemp" in desc.lower() or "switch out" in desc.lower():
            units_v = -abs(units_v)
        out.append({"date": parse_date(d).isoformat(), "code": None, "isin": cur, "amount": abs(num(amt)),
                    "units": units_v, "nav": num(nav), "kind": "redemption" if units_v < 0 else "purchase",
                    "source": "cas", "description": desc})
    return out


def cas_pdf_text(path, password):
    """Extract text from a (usually password-protected) CAS PDF. Needs `pypdf` and `cryptography`
    (requirements-sip.txt). The password is the one CAMS/KFintech set when the statement was requested."""
    try:
        from pypdf import PdfReader
    except ImportError as e:
        raise RuntimeError("CAS import needs: .venv/bin/pip install -r requirements-sip.txt") from e
    rd = PdfReader(path)
    if rd.is_encrypted and not rd.decrypt(password):
        raise ValueError("wrong CAS password")
    return "\n".join(p.extract_text() or "" for p in rd.pages)
