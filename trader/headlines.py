"""Top market headlines for the morning brief: what could push the market or a stock up or down today.

Headlines come from the `news` table (ET Markets, ET Stocks, Business Standard, Mint RSS - collected hourly by
`collect news`, refreshed once more right before the brief). Claude (claude -p, no tools) only PICKS and LABELS
headlines by number; the brief prints the original headline text, so nothing is invented. Its one-line reason
is dropped if it contains digits (LLM output never supplies numbers - CLAUDE.md). If Claude is unavailable a
keyword ranking is used instead.

Caveat for the owner: headlines are context, not a tested signal (no study shows they beat random picks).
"""

import html
import json
import re
import subprocess
from email.utils import parsedate_to_datetime
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLAUDE = str(Path.home() / ".local/bin/claude")
SOURCES = {"et_markets": "ET", "et_stocks": "ET", "business_standard": "BS", "livemint": "Mint"}   # pib: Hindi, skipped
TAGS = {"headwind": "DOWN-RISK", "tailwind": "SUPPORT", "stock": "STOCK"}

PROMPT = """You pick market-moving news for an Indian retail investor's 8 am brief (NSE stocks, swing trades and
index funds). Below are numbered headlines from the last hours. Pick at most {n}: the ones most likely to move
the Indian market or specific NSE stocks today - macro headwinds (FII selling, rupee, crude, rates, US/China,
tariffs, geopolitics, regulation), tailwinds, and stock-specific news (results, orders, deals, downgrades,
upgrades, block deals, regulatory action). Skip foreign-only stories with no India angle, opinion pieces,
"stocks to buy" tips, and duplicates (keep the clearest one).
Answer with JSON only, no prose: [{{"i": <number>, "tag": "headwind"|"tailwind"|"stock",
"why": "<why it matters for Indian stocks, max 12 words, no numbers>"}}], most important first.

{lines}"""

KEYWORDS = {  # fallback ranking only
    "headwind": ["fii sell", "fpi sell", "outflow", "rupee", "crude", "oil price", "rate hike", "tariff", "war",
                 "sanction", "downgrade", "sebi", "slump", "crash", "selloff", "sell-off", "recession", "inflation"],
    "tailwind": ["rate cut", "fii buy", "fpi buy", "inflow", "upgrade", "rally", "stimulus", "record high"],
    "stock": ["q3", "q4", "q1", "q2", "results", "order", "block deal", "bulk deal", "stake", "acquisition",
              "merger", "ipo", "buyback", "dividend", "target price"],
}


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


def parse_picks(text, n_items, limit):
    """Claude's JSON -> [(index, tag, why)]; tolerant of code fences / extra prose; invalid entries dropped."""
    m = re.search(r"\[.*\]", text or "", re.S)
    try:
        data = json.loads(m.group(0)) if m else []
    except json.JSONDecodeError:
        return []
    out, used = [], set()
    for d in data if isinstance(data, list) else []:
        try:
            i, tag = int(d.get("i")), str(d.get("tag", "")).lower()
        except (TypeError, ValueError, AttributeError):
            continue
        if not (1 <= i <= n_items) or tag not in TAGS or i in used:
            continue
        why = str(d.get("why") or "").strip()
        if re.search(r"\d", why) or len(why) > 120:      # no LLM numbers
            why = ""
        used.add(i)
        out.append((i - 1, tag, why))
    return out[:limit]


def keyword_picks(items, limit):
    scored = []
    for k, it in enumerate(items):
        t = it["title"].lower()
        for tag, words in KEYWORDS.items():
            hits = sum(w in t for w in words)
            if hits:
                scored.append((hits, -k, k, tag))
                break
    return [(k, tag, "") for _, _, k, tag in sorted(scored, reverse=True)[:limit]]


def claude_picks(items, limit, timeout=240):
    lines = "\n".join(f"{k + 1}. {it['title']}" for k, it in enumerate(items))
    cmd = [CLAUDE, "-p", PROMPT.format(n=limit, lines=lines), "--model", "sonnet", "--output-format", "json",
           "--disallowedTools", "Bash", "Read", "Edit", "Write", "Grep", "Glob", "WebFetch", "WebSearch", "NotebookEdit"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=ROOT)
        return parse_picks(json.loads(r.stdout).get("result", ""), len(items), limit)
    except (OSError, subprocess.SubprocessError, ValueError):
        return []


def section(con, now=None, limit=8, use_claude=True):
    now = now or datetime.now(timezone.utc)
    rows = con.execute("SELECT source, published, title, link FROM news WHERE fetched_at >= ?",
                       ((now - timedelta(hours=40)).isoformat(timespec="seconds"),)).fetchall()
    items = recent(rows, now)[:150]
    if not items:
        return ["NEWS: no headlines in the last 16 hours (check `collect news`)"]
    picks = claude_picks(items, limit) if use_claude else []
    how = "picked by Claude"
    if not picks:
        picks, how = keyword_picks(items, limit), "keyword match - Claude unavailable"
    if not picks:
        return [f"NEWS: nothing market-moving among {len(items)} headlines"]
    lines = [f"NEWS ({how}; context, not a signal)"]
    for k, tag, why in picks:
        it = items[k]
        lines.append(f"  [{TAGS[tag]}] {it['title']} ({SOURCES[it['source']]})" + (f"\n     -> {why}" if why else ""))
    return lines
