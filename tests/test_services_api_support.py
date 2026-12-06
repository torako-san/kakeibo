"""API のために足したサービス関数(ページ分け・1件削除)と、日付の形式の厳密化のテスト。"""
from datetime import date

import pytest

from kakeibo import db
from kakeibo.errors import NotFoundError, ValidationError
from kakeibo.schemas import ExpenseFilter, ExpenseIn
from kakeibo.services import expenses

FOOD = 1


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    db.init_db(c)
    for day in range(1, 6):
        db.add_expense(c, date(2026, 12, day), day * 100, FOOD, f"m{day}")
    yield c
    c.close()


def test_page_all(conn):
    page = expenses.list_expenses_page(conn)
    assert [e.memo for e in page.items] == ["m5", "m4", "m3", "m2", "m1"]
    assert (page.total_count, page.total_amount, page.limit, page.offset) == (5, 1500, None, 0)


def test_page_limit_offset(conn):
    page = expenses.list_expenses_page(conn, ExpenseFilter(), limit=2, offset=1)
    assert [e.memo for e in page.items] == ["m4", "m3"]
    assert (page.total_count, page.total_amount, page.limit, page.offset) == (5, 1500, 2, 1)
    assert expenses.list_expenses_page(conn, limit=2, offset=99).items == ()


def test_page_with_filter(conn):
    page = expenses.list_expenses_page(conn, ExpenseFilter(start=date(2026, 12, 4)), limit=1)
    assert [e.memo for e in page.items] == ["m5"]
    assert (page.total_count, page.total_amount) == (2, 900)
    assert page.to_dict()["items"][0]["date"] == "2026-12-05"


@pytest.mark.parametrize("limit, offset, fields", [
    (0, 0, {"limit"}), (1001, 0, {"limit"}), (None, -1, {"offset"}), (0, -1, {"limit", "offset"}),
])
def test_page_invalid(conn, limit, offset, fields):
    with pytest.raises(ValidationError) as info:
        expenses.list_expenses_page(conn, limit=limit, offset=offset)
    assert set(info.value.errors) == fields


def test_delete_expense(conn):
    target = expenses.list_expenses(conn)[0].id
    expenses.delete_expense(conn, target)
    assert target not in [e.id for e in expenses.list_expenses(conn)]
    with pytest.raises(NotFoundError) as info:
        expenses.delete_expense(conn, target)
    assert (info.value.resource, info.value.key) == ("expense", target)


@pytest.mark.parametrize("text", ["20261201", "2026-12-1", "2026/12/01", "2026-12-01T00:00", " 2026-12-01"])
def test_dates_must_be_yyyy_mm_dd(conn, text):
    with pytest.raises(ValidationError) as info:
        expenses.list_expenses(conn, ExpenseFilter(start=text))
    assert "YYYY-MM-DD" in info.value.errors["start"]
    with pytest.raises(ValidationError) as info:
        expenses.create_expense(conn, ExpenseIn(text, 100, FOOD))
    assert "YYYY-MM-DD" in info.value.errors["date"]


def test_dates_accept_yyyy_mm_dd_string(conn):
    assert len(expenses.list_expenses(conn, ExpenseFilter(start="2026-12-04"))) == 2
