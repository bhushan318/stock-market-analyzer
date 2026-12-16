import datetime as dt

from trader import brief as B


def test_trading_day():
    assert B.is_trading_day(dt.date(2026, 12, 16))
    assert not B.is_trading_day(dt.date(2026, 12, 19))                       # Saturday
    assert not B.is_trading_day(dt.date(2026, 12, 25), ["2026-12-25"])


def test_gap_reading_buckets():
    assert "-1.22%" in B.gap_reading(-2.5)
    assert "+0.23%" in B.gap_reading(0.3)
    assert "+1.26%" in B.gap_reading(2.0)


def test_last_change_skips_nan():
    d1, d2 = dt.date(2026, 12, 15), dt.date(2026, 12, 16)
    d, last, pct = B.last_change([(d1, 100.0), (d2, 102.0), (dt.date(2026, 12, 17), float("nan"))])
    assert (d, last) == (d2, 102.0) and abs(pct - 2.0) < 1e-9
    assert B.last_change([(d1, 100.0)]) is None


def test_yield_in_bp():
    assert B.fmt_line("US 10y yield", (dt.date(2026, 12, 16), 4.86, 0.5), 4.84) == "US 10y yield 4.86% (+2 bp, 16 Dec)"


def test_next_instalment():
    sip = {"instalment": {"day": 5, "amount": 100000, "start": "2027-01-05"}}
    assert B.next_instalment(dt.date(2026, 12, 16), sip)[:2] == (dt.date(2027, 1, 5), 20)
    assert B.next_instalment(dt.date(2027, 1, 5), sip)[:2] == (dt.date(2027, 1, 5), 0)
    assert B.next_instalment(dt.date(2027, 1, 6), sip)[:2] == (dt.date(2027, 2, 5), 30)
    assert B.next_instalment(dt.date(2027, 12, 20), sip)[0] == dt.date(2028, 1, 5)
