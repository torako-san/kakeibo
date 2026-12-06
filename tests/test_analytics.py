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
