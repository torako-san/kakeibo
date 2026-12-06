import pytest

from kakeibo import analytics


@pytest.mark.parametrize(
    "current, previous, expected",
    [
        (1100, 1000, 0.1),
        (500, 1000, -0.5),
        (1000, 1000, 0.0),
        (0, 1000, -1.0),
    ],
)
def test_change_rate(current, previous, expected):
    assert analytics.change_rate(current, previous) == pytest.approx(expected)


@pytest.mark.parametrize("current", [0, 1000])
def test_change_rate_without_previous_is_none(current):
    assert analytics.change_rate(current, 0) is None


# ---- 月別推移 ----
from datetime import date  # noqa: E402


def test_month_range_within_and_across_years():
    assert analytics.month_range(date(2026, 3, 15), date(2026, 6, 1)) == [
        date(2026, 3, 1), date(2026, 4, 1), date(2026, 5, 1), date(2026, 6, 1),
    ]
    assert analytics.month_range(date(2026, 11, 1), date(2027, 2, 28)) == [
        date(2026, 11, 1), date(2026, 12, 1), date(2027, 1, 1), date(2027, 2, 1),
    ]
    assert analytics.month_range(date(2026, 5, 1), date(2026, 5, 31)) == [date(2026, 5, 1)]
    assert analytics.month_range(date(2026, 6, 1), date(2026, 5, 1)) == []


def test_fill_months_fills_gaps_with_zero():
    totals = [("2026-10", 800), ("2026-12", 1200)]
    assert analytics.fill_months(totals, date(2026, 9, 1), date(2027, 1, 1)) == [
        (date(2026, 9, 1), 0),
        (date(2026, 10, 1), 800),
        (date(2026, 11, 1), 0),       # 抜けた月は 0 円
        (date(2026, 12, 1), 1200),
        (date(2027, 1, 1), 0),        # 年をまたぐ
    ]


def test_fill_months_drops_months_outside_range():
    totals = [("2025-12", 999), ("2026-01", 100), ("2026-03", 300), ("2026-04", 999)]
    assert analytics.fill_months(totals, date(2026, 1, 1), date(2026, 3, 1)) == [
        (date(2026, 1, 1), 100), (date(2026, 2, 1), 0), (date(2026, 3, 1), 300),
    ]


def test_fill_months_without_data():
    assert analytics.fill_months([], date(2026, 11, 1), date(2027, 1, 1)) == [
        (date(2026, 11, 1), 0), (date(2026, 12, 1), 0), (date(2027, 1, 1), 0),
    ]


TODAY = date(2027, 2, 15)


def test_monthly_trend_recent_months_cross_year():
    totals = [("2026-08", 50), ("2026-09", 100), ("2026-12", 300), ("2027-02", 200)]
    assert analytics.monthly_trend(totals, months=6, today=TODAY) == [
        (date(2026, 9, 1), 100), (date(2026, 10, 1), 0), (date(2026, 11, 1), 0),
        (date(2026, 12, 1), 300), (date(2027, 1, 1), 0), (date(2027, 2, 1), 200),
    ]  # 2026-08 は期間外なので切り出さない


def test_monthly_trend_12_months_without_data():
    result = analytics.monthly_trend([], months=12, today=TODAY)
    assert len(result) == 12
    assert result[0] == (date(2026, 3, 1), 0) and result[-1] == (date(2027, 2, 1), 0)


def test_monthly_trend_all_from_first_data_month_to_this_month():
    totals = [("2025-11", 10), ("2026-02", 20)]
    result = analytics.monthly_trend(totals, months=None, today=TODAY)
    assert result[0] == (date(2025, 11, 1), 10)
    assert result[-1] == (date(2027, 2, 1), 0)
    assert len(result) == 16  # 2025-11 〜 2027-02
    assert sum(total for _, total in result) == 30


def test_monthly_trend_all_includes_future_months_with_data():
    result = analytics.monthly_trend([("2027-04", 500)], months=None, today=TODAY)
    assert [m for m, _ in result] == [date(2027, 2, 1), date(2027, 3, 1), date(2027, 4, 1)]


def test_monthly_trend_all_without_data_is_this_month_only():
    assert analytics.monthly_trend([], months=None, today=TODAY) == [(date(2027, 2, 1), 0)]


def test_monthly_trend_rejects_non_positive_months():
    import pytest

    with pytest.raises(ValueError):
        analytics.monthly_trend([], months=0, today=TODAY)


def test_month_label():
    assert analytics.month_label(date(2026, 12, 1)) == "2026年12月"
    assert analytics.month_label(date(2027, 1, 31)) == "2027年1月"
