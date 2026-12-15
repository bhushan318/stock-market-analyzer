"""Live paper bot (trader/paper_live.py): month-end logic. Parity with the backtest is checked end-to-end by
`python -m trader paper simulate` (AUDIT/round3/results/paper_parity_simulated.csv)."""

from datetime import date

from trader.paper_live import last_weekday_of_month, month_final


def test_month_final_only_once_next_month_started():
    assert not month_final(date(2026, 11, 30), date(2026, 11, 30))
    assert month_final(date(2026, 11, 30), date(2026, 12, 1))
    assert month_final(date(2026, 12, 31), date(2027, 1, 1))


def test_last_weekday_of_month():
    assert last_weekday_of_month(date(2026, 11, 30))       # Monday, last day
    assert last_weekday_of_month(date(2026, 10, 30))       # Friday before a weekend that ends the month
    assert not last_weekday_of_month(date(2026, 11, 27))
