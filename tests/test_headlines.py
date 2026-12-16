from datetime import datetime, timezone

from trader import extra, headlines as H

NOW = datetime(2026, 12, 17, 2, 30, tzinfo=timezone.utc)   # 08:00 IST


def test_recent_filters_age_source_and_duplicates():
    rows = [("et_markets", "Thu, 17 Dec 2026 07:30:00 +0530", "Rupee falls to record low", "a"),
            ("livemint", "Thu, 17 Dec 2026 07:00:00 +0530", "Rupee falls to record low!", "b"),      # duplicate title
            ("pib", "Thu, 17 Dec 2026 07:00:00 +0530", "हिंदी शीर्षक", "c"),                           # skipped source
            ("business_standard", "Mon, 14 Dec 2026 07:00:00 +0530", "Old story", "d"),               # too old
            ("et_stocks", "garbage date", "No date", "e"),
            ("livemint", "Thu, 17 Dec 2026 06:00:00 +0530", "M&amp;M shares jump", "f")]
    out = H.recent(rows, NOW)
    assert [o["link"] for o in out] == ["a", "f"] and out[1]["title"] == "M&M shares jump"


def test_parse_picks_validates_and_drops_llm_numbers():
    text = '```json\n[{"i": 2, "tag": "headwind", "why": "Weak rupee hurts FII flows"},' \
           '{"i": 9, "tag": "stock", "why": "out of range"}, {"i": 1, "tag": "STOCK", "why": "Target cut by 20%"},' \
           '{"i": 2, "tag": "stock", "why": "dup"}, {"i": 3, "tag": "bogus"}]\n```'
    assert H.parse_picks(text, 3, 8) == [(1, "headwind", "Weak rupee hurts FII flows"), (0, "stock", "")]
    assert H.parse_picks("no json here", 3, 8) == []


def test_keyword_fallback():
    items = [{"title": "Sensex flat"}, {"title": "FII selling and weak rupee weigh"}, {"title": "TCS Q3 results today"}]
    assert H.keyword_picks(items, 5) == [(1, "headwind", ""), (2, "stock", "")]


def test_loose_rss_parser_handles_bad_xml():
    bad = (b'<?xml version="1.0"?><rss><channel><item><title><![CDATA[PSU banks & fall]]></title>'
           b'<link>https://x/1</link><pubDate>Wed, 16 Dec 2026 20:01:33 +0530</pubDate>'
           b'<description>bad \x01 &nbsp token</description></item></channel></rss>')
    rows = extra.parse_news_rss(bad, "business_standard", "t")
    assert len(rows) == 1 and rows[0]["title"] == "PSU banks & fall" and rows[0]["link"] == "https://x/1"
