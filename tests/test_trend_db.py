"""カテゴリで絞った月別集計。既存の tests/test_db.py とは分けて置く。"""
import pytest

from kakeibo import db


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    db.init_db(c)
    for d, amount, cid in [
        ("2026-10-20", 800, 1), ("2026-11-03", 1200, 1), ("2026-11-10", 300, 3),
        ("2026-11-12", 5000, 7), ("2026-12-01", 400, 2), ("2027-01-05", 700, 3),
    ]:
        db.add_expense(c, d, amount, cid)
    yield c
    c.close()


def test_sum_by_month_in_categories_single(conn):
    assert db.sum_by_month_in_categories(conn, [3]) == [("2026-11", 300), ("2027-01", 700)]


def test_sum_by_month_in_categories_multiple_or(conn):
    assert db.sum_by_month_in_categories(conn, [1, 3]) == [
        ("2026-10", 800), ("2026-11", 1500), ("2027-01", 700),
    ]


def test_sum_by_month_in_categories_with_period(conn):
    assert db.sum_by_month_in_categories(conn, [1, 3], start="2026-11-01", end="2026-12-31") == [
        ("2026-11", 1500),
    ]


@pytest.mark.parametrize("category_ids", [None, []])
def test_sum_by_month_in_categories_without_filter_matches_sum_by_month(conn, category_ids):
    assert db.sum_by_month_in_categories(conn, category_ids) == db.sum_by_month(conn)


def test_sum_by_month_in_categories_no_match(conn):
    assert db.sum_by_month_in_categories(conn, [9]) == []
