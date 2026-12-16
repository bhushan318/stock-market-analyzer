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


def test_classify():
    assert H.classify("FIIs sell Rs 5,000 crore as rupee hits record low")[0] == "headwind"
    assert H.classify("Larsen & Toubro gains 2%; stock nears record high")[0] == "stock"
    assert H.classify("Sebi bars market entities from IPO grey market platforms")[0] == "headwind"
    assert H.classify("How Sebi is rewriting market rules") is None             # regulator, but no direction
    assert H.classify("European luxury stocks hit four-year lows") is None      # no India angle, no global shock
    assert H.classify("Crude jumps 4% after Gulf attack, oil price spikes")[0] == "headwind"   # global shock
    assert H.classify("Zen Technologies: why broker sees 36% more upside in multibagger") is None   # tip piece


def test_keyword_picks_caps_each_kind():
    items = [{"title": f"Sensex tanks as FII selling continues {k}"} for k in range(6)] + \
            [{"title": "TCS shares jump after Q3 results"}]
    picks = H.keyword_picks(items, 8, per_tag=4)
    assert sum(p[1] == "headwind" for p in picks) == 4 and (6, "stock", "") in picks


def test_loose_rss_parser_handles_bad_xml():
    bad = (b'<?xml version="1.0"?><rss><channel><item><title><![CDATA[PSU banks & fall]]></title>'
           b'<link>https://x/1</link><pubDate>Wed, 16 Dec 2026 20:01:33 +0530</pubDate>'
           b'<description>bad \x01 &nbsp token</description></item></channel></rss>')
    rows = extra.parse_news_rss(bad, "business_standard", "t")
    assert len(rows) == 1 and rows[0]["title"] == "PSU banks & fall" and rows[0]["link"] == "https://x/1"
