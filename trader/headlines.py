"""Top market headlines for the morning brief: what could push the market or a stock up or down today.

Headlines come from the `news` table (ET Markets, ET Stocks, Business Standard, Mint RSS - collected hourly by
`collect news`, refreshed once more right before the brief). Picked by keyword rules only - no LLM, no tokens
(owner's choice 2026-12-16). Original headline text is printed.

Caveat for the owner: headlines are context, not a tested signal (no study shows they beat random picks).
"""

import html
import re
from email.utils import parsedate_to_datetime
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCES = {"et_markets": "ET", "et_stocks": "ET", "business_standard": "BS", "livemint": "Mint"}   # pib: Hindi, skipped
TAGS = {"headwind": "DOWN-RISK", "tailwind": "SUPPORT", "stock": "STOCK"}

KEYWORDS = {
    "headwind": ["fii sell", "fpi sell", "fiis sell", "fpis sell", "outflow", "rupee falls", "rupee slips", "rupee hits",
                 "record low", "crude", "oil price", "rate hike", "hawkish", "tariff", "war", "sanction", "recession",
                 "inflation", "bond yields rise", "yields rise", "sell-off", "selloff", "sensex tanks", "nifty falls",
                 "nifty slips", "sensex falls", "crash", "plunge", "slump", "tumble", "rout", "sebi bars", "sebi bans",
                 "probe", "default", "downgrade"],
    "tailwind": ["rate cut", "dovish", "fii buy", "fpi buy", "fiis buy", "fpis buy", "inflow", "upgrade", "rally",
                 "stimulus", "record high", "sensex jumps", "nifty jumps", "sensex rises", "nifty rises", "gst cut",
                 "rupee rises", "rupee gains", "crude falls", "oil falls"],
    "stock": ["q1 ", "q2 ", "q3 ", "q4 ", "results", "profit", "order win", "bags order", "wins order", "order worth",
              "block deal", "bulk deal", "stake", "acquisition", "acquires", "merger", "buyback", "dividend",
              "target price", "shares jump", "shares surge", "shares rise", "shares fall", "shares plunge", "shares slump",
              "shares rally", "shares zoom", "stock jumps", "stock falls", "gains", "nears record high", "hits record high", "mou", "contract", "listing", "ipo"],
}
INDIA = ["india", "indian", "nifty", "sensex", "rupee", "rbi", "sebi", "nse", "bse", "fii", "fpi", "dii", "gst",
         "psu", "crore", "cr ", "₹", "rs ", "mumbai", "delhi", "maharashtra", "govt", "centre", "budget"]
SKIP = ["do you own", "stop-loss", "stop loss", "multibagger", "more upside", "% upside", "sees upside", "stocks to buy", "stocks to sell", "buy or sell", "buy more or exit", "should you buy", "top picks",
        "recommend", "live updates", "live:", "quiz", "horoscope", "photos", "in pics"]


def norm(title):
    return re.sub(r"[^a-z0-9 ]", "", (title or "").lower()).strip()


def when(published):
    try:
        d = parsedate_to_datetime(published)
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError, IndexError):
        return None


def recent(rows, now, hours=16):
    """rows: (source, published, title, link) -> newest first, within `hours`, English sources, no duplicate titles."""
    cutoff, seen, out = now - timedelta(hours=hours), set(), []
    items = [(when(p), s, t, l) for s, p, t, l in rows if s in SOURCES and t]
    for d, s, t, l in sorted((x for x in items if x[0] and x[0] >= cutoff), key=lambda x: x[0], reverse=True):
        k = norm(t)[:80]
        if k in seen:
            continue
        seen.add(k)
        out.append({"when": d, "source": s, "title": html.unescape(t).strip(), "link": l})
    return out


def _has(text, phrase):
    """Whole-word match ('gains' must not match 'against'); phrases ending in a space or symbol match as typed."""
    p = phrase.strip()
    return re.search(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", text) is not None if p[-1:].isalnum() else phrase in text


def classify(title):
    """-> (tag, score) or None. Stock-specific needs a company-style headline; macro needs an India angle unless
    it is a global shock (crude, Fed/US rates, war, tariffs)."""
    t = " " + title.lower() + " "
    if any(w in t for w in SKIP):
        return None
    hits = {tag: sum(_has(t, w) for w in words) for tag, words in KEYWORDS.items()}
    india = any(_has(t, w) for w in INDIA)
    if (" sebi " in t or " rbi " in t) and (hits["headwind"] or hits["tailwind"]):                   # regulators: market-wide, not one stock
        return ("headwind" if hits["headwind"] >= hits["tailwind"] else "tailwind"), 2 + max(hits["headwind"], hits["tailwind"])
    if hits["stock"] and ("shares" in t or "stock" in t or "ltd" in t or india):
        return "stock", hits["stock"] + hits["headwind"] + hits["tailwind"]
    tag = "headwind" if hits["headwind"] >= hits["tailwind"] else "tailwind"
    if not hits[tag]:
        return None
    global_shock = any(_has(t, w) for w in ["crude", "oil", "fed", "us yields", "treasury", "war", "tariff", "china"])
    if not (india or global_shock):
        return None
    return tag, hits[tag] + (1 if india else 0)


def keyword_picks(items, limit, per_tag=4):
    """Highest score first (newer wins ties), at most per_tag of each kind so one theme can't fill the list."""
    scored = []
    for k, it in enumerate(items):
        c = classify(it["title"])
        if c:
            scored.append((c[1], -k, k, c[0]))
    out, n = [], {}
    for _, _, k, tag in sorted(scored, reverse=True):
        if n.get(tag, 0) < per_tag:
            n[tag] = n.get(tag, 0) + 1
            out.append((k, tag, ""))
        if len(out) == limit:
            break
    return out


def section(con, now=None, limit=8):
    now = now or datetime.now(timezone.utc)
    rows = con.execute("SELECT source, published, title, link FROM news WHERE fetched_at >= ?",
                       ((now - timedelta(hours=40)).isoformat(timespec="seconds"),)).fetchall()
    items = recent(rows, now)
    if not items:
        return ["NEWS: no headlines in the last 16 hours (check `collect news`)"]
    picks = keyword_picks(items, limit)
    if not picks:
        return [f"NEWS: nothing market-moving among {len(items)} headlines"]
    lines = ["NEWS (keyword-picked headlines; context, not a signal)"]
    order = {"headwind": 0, "stock": 1, "tailwind": 2}
    for k, tag, _ in sorted(picks, key=lambda p: order[p[1]]):
        it = items[k]
        lines.append(f"  [{TAGS[tag]}] {it['title']} ({SOURCES[it['source']]})")
    return lines
