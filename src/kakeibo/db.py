"""SQLite による支出データの永続化(CRUD)。

金額は整数(円)のみ扱う。日付は ISO 形式文字列 'YYYY-MM-DD' で保存する。
"""

from __future__ import annotations

import sqlite3
from datetime import date
from os import PathLike

DEFAULT_DB_PATH = "data/kakeibo.db"

DEFAULT_CATEGORIES = (
    "食費", "日用品", "交通費", "住居", "光熱費",
    "通信費", "娯楽", "衣服", "医療", "その他",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS expenses (
    id          INTEGER PRIMARY KEY,
    date        TEXT    NOT NULL,
    amount      INTEGER NOT NULL CHECK (typeof(amount) = 'integer' AND amount > 0),
    category_id INTEGER NOT NULL REFERENCES categories(id),
    memo        TEXT    NOT NULL DEFAULT '',
    created_at  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_expenses_date ON expenses(date);
"""

DateLike = date | str


def connect(path: str | PathLike[str] = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """接続を開く。外部キー制約を有効にし、行を dict 風に扱えるようにする。"""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """テーブルを作成し、初期カテゴリを投入する(何度呼んでもよい)。"""
    with conn:
        conn.executescript(SCHEMA)
        conn.executemany(
            "INSERT OR IGNORE INTO categories (name) VALUES (?)",
            [(name,) for name in DEFAULT_CATEGORIES],
        )


def list_categories(conn: sqlite3.Connection) -> list[dict]:
    rows = conn.execute("SELECT id, name FROM categories ORDER BY id").fetchall()
    return [dict(r) for r in rows]


# ---- 入力検証 ----

def _to_iso_date(value: DateLike) -> str:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        try:
            return date.fromisoformat(value).isoformat()
        except ValueError:
            pass
    raise ValueError(f"日付は YYYY-MM-DD 形式で指定してください: {value!r}")


def _validate_amount(amount: object) -> int:
    # bool は int のサブクラスなので明示的に除外する
    if not isinstance(amount, int) or isinstance(amount, bool):
        raise ValueError(f"金額は整数(円)で指定してください: {amount!r}")
    if amount <= 0:
        raise ValueError(f"金額は1円以上で指定してください: {amount}")
    return amount


def _validate_category(conn: sqlite3.Connection, category_id: int) -> int:
    row = conn.execute("SELECT 1 FROM categories WHERE id = ?", (category_id,)).fetchone()
    if row is None:
        raise ValueError(f"存在しないカテゴリです: {category_id!r}")
    return category_id


# ---- 支出 CRUD ----

def add_expense(
    conn: sqlite3.Connection,
    expense_date: DateLike,
    amount: int,
    category_id: int,
    memo: str = "",
) -> int:
    """支出を追加し、新しい id を返す。不正な入力は ValueError。"""
    params = (
        _to_iso_date(expense_date),
        _validate_amount(amount),
        _validate_category(conn, category_id),
        memo,
    )
    with conn:
        cur = conn.execute(
            "INSERT INTO expenses (date, amount, category_id, memo) VALUES (?, ?, ?, ?)",
            params,
        )
    return cur.lastrowid


def list_expenses(
    conn: sqlite3.Connection,
    start: DateLike | None = None,
    end: DateLike | None = None,
) -> list[dict]:
    """支出一覧を新しい順に返す。start / end は両端を含む。"""
    conditions: list[str] = []
    params: list[str] = []
    if start is not None:
        conditions.append("e.date >= ?")
        params.append(_to_iso_date(start))
    if end is not None:
        conditions.append("e.date <= ?")
        params.append(_to_iso_date(end))
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    rows = conn.execute(
        f"""
        SELECT e.id, e.date, e.amount, e.category_id,
               c.name AS category_name, e.memo
        FROM expenses e
        JOIN categories c ON c.id = e.category_id
        {where}
        ORDER BY e.date DESC, e.id DESC
        """,
        params,
    ).fetchall()
    return [dict(r) for r in rows]


def update_expense(
    conn: sqlite3.Connection,
    expense_id: int,
    expense_date: DateLike,
    amount: int,
    category_id: int,
    memo: str = "",
) -> bool:
    """支出を更新する。対象が存在しなければ False。不正な入力は ValueError。"""
    params = (
        _to_iso_date(expense_date),
        _validate_amount(amount),
        _validate_category(conn, category_id),
        memo,
        expense_id,
    )
    with conn:
        cur = conn.execute(
            "UPDATE expenses SET date = ?, amount = ?, category_id = ?, memo = ? WHERE id = ?",
            params,
        )
    return cur.rowcount > 0


def delete_expense(conn: sqlite3.Connection, expense_id: int) -> bool:
    """支出を削除する。対象が存在しなければ False。"""
    with conn:
        cur = conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
    return cur.rowcount > 0
