"""支出の一括追加(1トランザクション)。既存の tests/test_db.py とは分けて置く。"""
import sqlite3
from datetime import date

import pytest

from kakeibo import db


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    db.init_db(c)
    db.add_expense(c, "2026-11-30", 999, 1, "既存")
    yield c
    c.close()


def memos(conn):
    return [r["memo"] for r in db.list_expenses(conn)]


def test_add_expenses_inserts_all(conn):
    count = db.add_expenses(conn, [
        (date(2026, 12, 1), 1200, 1, "a"),
        ("2026-12-02", 300, 3, "b"),
        (date(2026, 12, 2), 500, 7, ""),
    ])
    assert count == 3
    rows = db.list_expenses(conn, start="2026-12-01")
    assert sorted((r["date"], r["amount"], r["category_id"], r["memo"]) for r in rows) == [
        ("2026-12-01", 1200, 1, "a"), ("2026-12-02", 300, 3, "b"), ("2026-12-02", 500, 7, ""),
    ]


def test_add_expenses_empty(conn):
    assert db.add_expenses(conn, []) == 0
    assert memos(conn) == ["既存"]


@pytest.mark.parametrize(
    "bad",
    [("2026-12-03", 0, 1, "x"), ("2026-12-03", 1.5, 1, "x"), ("2026-12-03", 100, 9999, "x"),
     ("2026/12/03", 100, 1, "x")],
)
def test_add_expenses_invalid_item_inserts_nothing(conn, bad):
    with pytest.raises(ValueError):
        db.add_expenses(conn, [("2026-12-01", 100, 1, "ok1"), ("2026-12-02", 200, 1, "ok2"), bad])
    assert memos(conn) == ["既存"]


def test_add_expenses_rolls_back_on_failure_midway(conn):
    conn.execute(
        "CREATE TRIGGER fail_mid BEFORE INSERT ON expenses WHEN NEW.memo = '失敗' "
        "BEGIN SELECT RAISE(ABORT, 'テスト用の失敗'); END"
    )
    with pytest.raises(sqlite3.Error):
        db.add_expenses(conn, [
            ("2026-12-01", 100, 1, "先に入る1"),
            ("2026-12-02", 200, 1, "先に入る2"),
            ("2026-12-03", 300, 1, "失敗"),
            ("2026-12-04", 400, 1, "後"),
        ])
    assert memos(conn) == ["既存"]
    assert not conn.in_transaction
