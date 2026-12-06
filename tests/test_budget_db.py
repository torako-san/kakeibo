"""予算テーブルの DB 操作。既存の tests/test_db.py とは分けて置く。"""
import sqlite3

import pytest

from kakeibo import db


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    db.init_db(c)
    yield c
    c.close()


def cid(conn, name):
    return next(c["id"] for c in db.list_categories(conn) if c["name"] == name)


# ---- カテゴリ別予算 ----

def test_no_budgets_initially(conn):
    assert db.list_category_budgets(conn) == []
    assert db.get_total_budget(conn) is None


def test_set_and_list_category_budgets(conn):
    db.set_category_budget(conn, cid(conn, "娯楽"), 10000)
    db.set_category_budget(conn, cid(conn, "食費"), 30000)
    assert db.list_category_budgets(conn) == [
        {"category_id": cid(conn, "食費"), "category_name": "食費", "amount": 30000},
        {"category_id": cid(conn, "娯楽"), "category_name": "娯楽", "amount": 10000},
    ]


def test_update_category_budget(conn):
    food = cid(conn, "食費")
    db.set_category_budget(conn, food, 30000)
    db.set_category_budget(conn, food, 25000)
    assert db.list_category_budgets(conn) == [
        {"category_id": food, "category_name": "食費", "amount": 25000}
    ]


def test_delete_category_budget(conn):
    food, fun = cid(conn, "食費"), cid(conn, "娯楽")
    db.set_category_budget(conn, food, 30000)
    db.set_category_budget(conn, fun, 10000)
    assert db.delete_category_budget(conn, food) is True
    assert [b["category_id"] for b in db.list_category_budgets(conn)] == [fun]


def test_delete_missing_category_budget_returns_false(conn):
    assert db.delete_category_budget(conn, cid(conn, "食費")) is False


@pytest.mark.parametrize("amount", [0, -1, 1.5, 1000.0, "1000", True, None])
def test_set_category_budget_rejects_invalid_amount(conn, amount):
    with pytest.raises(ValueError):
        db.set_category_budget(conn, cid(conn, "食費"), amount)
    assert db.list_category_budgets(conn) == []


def test_set_category_budget_rejects_unknown_category(conn):
    with pytest.raises(ValueError):
        db.set_category_budget(conn, 9999, 1000)
    assert db.list_category_budgets(conn) == []


def test_invalid_update_keeps_previous_budget(conn):
    food = cid(conn, "食費")
    db.set_category_budget(conn, food, 30000)
    with pytest.raises(ValueError):
        db.set_category_budget(conn, food, 0)
    assert db.list_category_budgets(conn)[0]["amount"] == 30000


def test_category_budget_check_constraint(conn):
    """アプリ層を経由しない書き込みも CHECK 制約で拒否される。

    数字だけの文字列("1000")は SQLite の型アフィニティで整数に変換されて入るため対象外。
    """
    for bad in (0, -5, 1.5, "abc", "1,000"):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO category_budgets (category_id, amount) VALUES (?, ?)",
                (cid(conn, "食費"), bad),
            )


def test_category_budget_foreign_key(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO category_budgets (category_id, amount) VALUES (?, ?)", (9999, 1000)
        )


# ---- 全体予算 ----

def test_set_update_delete_total_budget(conn):
    db.set_total_budget(conn, 100000)
    assert db.get_total_budget(conn) == 100000
    db.set_total_budget(conn, 80000)
    assert db.get_total_budget(conn) == 80000
    assert db.delete_total_budget(conn) is True
    assert db.get_total_budget(conn) is None
    assert db.delete_total_budget(conn) is False


@pytest.mark.parametrize("amount", [0, -1, 1.5, "1000", True, None])
def test_set_total_budget_rejects_invalid_amount(conn, amount):
    db.set_total_budget(conn, 50000)
    with pytest.raises(ValueError):
        db.set_total_budget(conn, amount)
    assert db.get_total_budget(conn) == 50000


def test_total_budget_is_single_row(conn):
    db.set_total_budget(conn, 1000)
    db.set_total_budget(conn, 2000)
    assert conn.execute("SELECT COUNT(*) FROM total_budget").fetchone()[0] == 1
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO total_budget (id, amount) VALUES (2, 1000)")


def test_total_budget_check_constraint(conn):
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("INSERT INTO total_budget (id, amount) VALUES (1, 0)")


# ---- 既存 DB への追加(マイグレーション) ----

OLD_SCHEMA = """
CREATE TABLE categories (id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE expenses (
    id INTEGER PRIMARY KEY, date TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK (typeof(amount) = 'integer' AND amount > 0),
    category_id INTEGER NOT NULL REFERENCES categories(id),
    memo TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def test_init_db_adds_budget_tables_to_existing_db(tmp_path):
    path = tmp_path / "old.db"
    old = sqlite3.connect(path)
    old.executescript(OLD_SCHEMA)
    old.execute("INSERT INTO categories (id, name) VALUES (1, '食費'), (2, '独自カテゴリ')")
    old.execute("INSERT INTO expenses (date, amount, category_id, memo) VALUES ('2026-11-01', 1500, 2, '既存')")
    old.commit()
    old.close()

    conn = db.connect(path)
    db.init_db(conn)
    # 既存データはそのまま
    rows = db.list_expenses(conn)
    assert [(r["amount"], r["category_name"], r["memo"]) for r in rows] == [(1500, "独自カテゴリ", "既存")]
    assert "独自カテゴリ" in [c["name"] for c in db.list_categories(conn)]
    # 予算テーブルが使える
    db.set_category_budget(conn, 2, 5000)
    db.set_total_budget(conn, 20000)
    conn.close()

    # もう一度 init_db しても予算は消えない
    conn = db.connect(path)
    db.init_db(conn)
    assert db.list_category_budgets(conn)[0]["amount"] == 5000
    assert db.get_total_budget(conn) == 20000
    conn.close()


# ---- まとめて保存(1トランザクション) ----

def snapshot(conn):
    return (
        {b["category_name"]: b["amount"] for b in db.list_category_budgets(conn)},
        db.get_total_budget(conn),
    )


@pytest.fixture
def budgeted(conn):
    """保存前の状態: 食費 30,000 / 娯楽 10,000 / 全体 100,000。"""
    db.set_category_budget(conn, cid(conn, "食費"), 30000)
    db.set_category_budget(conn, cid(conn, "娯楽"), 10000)
    db.set_total_budget(conn, 100000)
    return snapshot(conn)


def test_save_budgets_applies_all_changes(conn, budgeted):
    db.save_budgets(
        conn,
        total=80000,
        category_amounts={
            cid(conn, "食費"): 25000,    # 変更
            cid(conn, "娯楽"): None,     # 削除
            cid(conn, "交通費"): 6000,   # 追加
            cid(conn, "医療"): None,     # 未設定のまま削除 → 何も起きない
        },
    )
    assert snapshot(conn) == ({"食費": 25000, "交通費": 6000}, 80000)


def test_save_budgets_can_delete_total(conn, budgeted):
    db.save_budgets(conn, total=None, category_amounts={})
    assert snapshot(conn) == (budgeted[0], None)


def add_failing_trigger(conn, table, when="1"):
    """指定テーブルへの書き込みを途中で失敗させるトリガー(テスト用)。"""
    for event in ("INSERT", "UPDATE"):
        conn.execute(
            f"CREATE TRIGGER fail_{table}_{event.lower()} BEFORE {event} ON {table} "
            f"WHEN {when} BEGIN SELECT RAISE(ABORT, 'テスト用の失敗'); END"
        )


def test_save_budgets_rolls_back_when_a_later_category_write_fails(conn, budgeted):
    fun = cid(conn, "娯楽")
    add_failing_trigger(conn, "category_budgets", when=f"NEW.category_id = {fun}")

    with pytest.raises(sqlite3.Error):
        db.save_budgets(
            conn,
            total=50000,
            category_amounts={
                cid(conn, "食費"): None,       # 削除(先に実行される)
                cid(conn, "交通費"): 6000,     # 追加(先に実行される)
                fun: 20000,                    # ここで失敗
            },
        )
    assert snapshot(conn) == budgeted       # 何も変わっていない
    assert not conn.in_transaction


def test_save_budgets_rolls_back_when_total_write_fails(conn, budgeted):
    add_failing_trigger(conn, "total_budget")

    with pytest.raises(sqlite3.Error):
        db.save_budgets(
            conn,
            total=50000,
            category_amounts={cid(conn, "食費"): 1, cid(conn, "交通費"): 6000},
        )
    assert snapshot(conn) == budgeted
    assert not conn.in_transaction


def test_save_budgets_rolls_back_when_total_delete_fails(conn, budgeted):
    conn.execute(
        "CREATE TRIGGER fail_total_delete BEFORE DELETE ON total_budget "
        "BEGIN SELECT RAISE(ABORT, 'テスト用の失敗'); END"
    )
    with pytest.raises(sqlite3.Error):
        db.save_budgets(conn, total=None, category_amounts={cid(conn, "食費"): None})
    assert snapshot(conn) == budgeted


@pytest.mark.parametrize("bad", [0, -1, 1.5, "1000", True])
def test_save_budgets_invalid_amount_changes_nothing(conn, budgeted, bad):
    with pytest.raises(ValueError):
        db.save_budgets(
            conn, total=50000,
            category_amounts={cid(conn, "食費"): None, cid(conn, "交通費"): bad},
        )
    assert snapshot(conn) == budgeted


def test_save_budgets_invalid_total_changes_nothing(conn, budgeted):
    with pytest.raises(ValueError):
        db.save_budgets(conn, total=0, category_amounts={cid(conn, "食費"): None})
    assert snapshot(conn) == budgeted


def test_save_budgets_unknown_category_changes_nothing(conn, budgeted):
    with pytest.raises(ValueError):
        db.save_budgets(
            conn, total=50000, category_amounts={cid(conn, "食費"): 1, 9999: 1000}
        )
    assert snapshot(conn) == budgeted


def test_connection_usable_after_rollback(conn, budgeted):
    add_failing_trigger(conn, "total_budget")
    with pytest.raises(sqlite3.Error):
        db.save_budgets(conn, total=1, category_amounts={})
    conn.execute("DROP TRIGGER fail_total_budget_insert")
    conn.execute("DROP TRIGGER fail_total_budget_update")
    db.save_budgets(conn, total=1, category_amounts={cid(conn, "食費"): 2})
    assert snapshot(conn) == ({"食費": 2, "娯楽": 10000}, 1)
