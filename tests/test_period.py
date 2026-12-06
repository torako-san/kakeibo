from datetime import date

import pytest

from kakeibo import period


@pytest.mark.parametrize(
    "month, expected",
    [
        (date(2026, 12, 1), (date(2026, 12, 1), date(2026, 12, 31))),
        (date(2026, 2, 15), (date(2026, 2, 1), date(2026, 2, 28))),
        (date(2028, 2, 1), (date(2028, 2, 1), date(2028, 2, 29))),  # うるう年
        (date(2026, 4, 30), (date(2026, 4, 1), date(2026, 4, 30))),
    ],
)
def test_month_bounds(month, expected):
    assert period.month_bounds(month) == expected


@pytest.mark.parametrize(
    "month, n, expected",
    [
        (date(2026, 12, 1), 1, date(2027, 1, 1)),
        (date(2026, 1, 1), -1, date(2025, 12, 1)),
        (date(2026, 3, 31), -1, date(2026, 2, 1)),  # 月末日でも月初に揃える
        (date(2026, 6, 10), 0, date(2026, 6, 1)),
        (date(2026, 6, 1), -18, date(2024, 12, 1)),
    ],
)
def test_shift_month(month, n, expected):
    assert period.shift_month(month, n) == expected
