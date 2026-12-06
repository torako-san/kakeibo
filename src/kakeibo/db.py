"""SQLite による支出データの永続化(CRUD)。

金額は整数(円)のみ扱う。日付は ISO 形式文字列 'YYYY-MM-DD' で保存する。
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Mapping, Sequence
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

-- カテゴリ別の月額予算(毎月同じ値)。行がなければ予算なし
CREATE TABLE IF NOT EXISTS category_budgets (
    category_id INTEGER PRIMARY KEY REFERENCES categories(id) ON DELETE CASCADE,
    amount      INTEGER NOT NULL CHECK (typeof(amount) = 'integer' AND amount > 0),
    updated_at  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 全体の月額予算。id = 1 の1行だけ持てる。行がなければ予算なし
CREATE TABLE IF NOT EXISTS total_budget (
    id         INTEGER PRIMARY KEY CHECK (id = 1),
    amount     INTEGER NOT NULL CHECK (typeof(amount) = 'integer' AND amount > 0),
    updated_at TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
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


def _escape_like(text: str) -> str:
    """LIKE のワイルドカード(% _)とエスケープ文字自身を無効化する。"""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _build_where(
    start: DateLike | None = None,
    end: DateLike | None = None,
    category_ids: Sequence[int] | None = None,
    keyword: str | None = None,
) -> tuple[str, list]:
    """絞り込み条件(すべて AND)の WHERE 句とパラメータを作る。

    SQL に入るのは固定の文字列とプレースホルダだけで、値はパラメータで渡す。
    """
    conditions: list[str] = []
    params: list = []
    if start is not None:
        conditions.append("e.date >= ?")
        params.append(_to_iso_date(start))
    if end is not None:
        conditions.append("e.date <= ?")
        params.append(_to_iso_date(end))
    if category_ids:
        placeholders = ", ".join("?" for _ in category_ids)
        conditions.append(f"e.category_id IN ({placeholders})")
        params.extend(category_ids)
    if keyword:
        # SQLite の LIKE は ASCII の大文字小文字を区別しない
        conditions.append("e.memo LIKE ? ESCAPE '\\'")
        params.append(f"%{_escape_like(keyword)}%")
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    return where, params


def add_expenses(
    conn: sqlite3.Connection,
    items: Iterable[tuple[DateLike, int, int, str]],
) -> int:
    """支出をまとめて追加し、追加した件数を返す。

    items: (日付, 金額, カテゴリ id, メモ) の並び。
    先にすべての値を検証し(不正なら ValueError、何も追加しない)、
    追加は1回のトランザクションで行う。途中で例外が起きたらすべてロールバックする。
    """
    known_categories: set[int] = set()
    params = []
    for expense_date, amount, category_id, memo in items:
        if category_id not in known_categories:
            known_categories.add(_validate_category(conn, category_id))
        params.append((_to_iso_date(expense_date), _validate_amount(amount), category_id, memo))
    with conn:
        conn.executemany(
            "INSERT INTO expenses (date, amount, category_id, memo) VALUES (?, ?, ?, ?)",
            params,
        )
    return len(params)


def list_expenses(
    conn: sqlite3.Connection,
    start: DateLike | None = None,
    end: DateLike | None = None,
    category_ids: Sequence[int] | None = None,
    keyword: str | None = None,
) -> list[dict]:
    """支出一覧を新しい順に返す。

    - start / end: 期間(両端を含む)
    - category_ids: いずれかのカテゴリに一致(None または空なら絞り込まない)
    - keyword: メモの部分一致(None または空文字なら絞り込まない)
    指定した条件はすべて AND で組み合わせる。
    """
    where, params = _build_where(start, end, category_ids, keyword)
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


def summarize(
    conn: sqlite3.Connection,
    start: DateLike | None = None,
    end: DateLike | None = None,
    category_ids: Sequence[int] | None = None,
    keyword: str | None = None,
) -> dict:
    """絞り込み条件に合う支出の {"total": 合計金額, "count": 件数} を返す。

    条件は list_expenses と同じ。
    """
    where, params = _build_where(start, end, category_ids, keyword)
    row = conn.execute(
        f"SELECT COALESCE(SUM(e.amount), 0), COUNT(*) FROM expenses e {where}",
        params,
    ).fetchone()
    return {"total": row[0], "count": row[1]}


def sum_by_category(
    conn: sqlite3.Connection,
    start: DateLike | None = None,
    end: DateLike | None = None,
) -> list[tuple[str, int]]:
    """カテゴリ別の合計を [(カテゴリ名, 合計金額), ...] で返す。金額の多い順。

    支出のないカテゴリは含めない。
    """
    where, params = _build_where(start, end)
    rows = conn.execute(
        f"""
        SELECT c.name, SUM(e.amount) AS total
        FROM expenses e
        JOIN categories c ON c.id = e.category_id
        {where}
        GROUP BY c.id
        ORDER BY total DESC, c.id
        """,
        params,
    ).fetchall()
    return [(r[0], r[1]) for r in rows]


def sum_by_month(
    conn: sqlite3.Connection,
    start: DateLike | None = None,
    end: DateLike | None = None,
) -> list[tuple[str, int]]:
    """月別の合計を [('YYYY-MM', 合計金額), ...] で返す。古い月から順。

    支出のない月は含めない。
    """
    where, params = _build_where(start, end)
    rows = conn.execute(
        f"""
        SELECT substr(e.date, 1, 7) AS month, SUM(e.amount) AS total
        FROM expenses e
        {where}
        GROUP BY month
        ORDER BY month
        """,
        params,
    ).fetchall()
    return [(r[0], r[1]) for r in rows]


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


def sum_by_month_in_categories(
    conn: sqlite3.Connection,
    category_ids: Sequence[int] | None,
    start: DateLike | None = None,
    end: DateLike | None = None,
) -> list[tuple[str, int]]:
    """指定カテゴリ(いずれか)の月別合計を [('YYYY-MM', 合計金額), ...] で古い月から返す。

    category_ids が None または空なら、すべてのカテゴリ(sum_by_month と同じ結果)。
    支出のない月は含めない。
    """
    where, params = _build_where(start, end, category_ids)
    rows = conn.execute(
        f"""
        SELECT substr(e.date, 1, 7) AS month, SUM(e.amount) AS total
        FROM expenses e
        {where}
        GROUP BY month
        ORDER BY month
        """,
        params,
    ).fetchall()
    return [(r[0], r[1]) for r in rows]


# ---- 予算 ----

def list_category_budgets(conn: sqlite3.Connection) -> list[dict]:
    """カテゴリ別予算を [{"category_id", "category_name", "amount"}] でカテゴリ id 順に返す。"""
    rows = conn.execute(
        """
        SELECT b.category_id, c.name AS category_name, b.amount
        FROM category_budgets b
        JOIN categories c ON c.id = b.category_id
        ORDER BY b.category_id
        """
    ).fetchall()
    return [dict(r) for r in rows]


# 書き込み用の内部関数。コミットしないので、呼び出し側のトランザクションにまとめられる

def _write_category_budget(conn: sqlite3.Connection, category_id: int, amount: int | None) -> int:
    """amount が None なら削除、それ以外は追加または上書き。影響した行数を返す。"""
    if amount is None:
        cur = conn.execute("DELETE FROM category_budgets WHERE category_id = ?", (category_id,))
    else:
        cur = conn.execute(
            """
            INSERT INTO category_budgets (category_id, amount) VALUES (?, ?)
            ON CONFLICT (category_id)
            DO UPDATE SET amount = excluded.amount, updated_at = CURRENT_TIMESTAMP
            """,
            (category_id, amount),
        )
    return cur.rowcount


def _write_total_budget(conn: sqlite3.Connection, amount: int | None) -> int:
    """amount が None なら削除、それ以外は追加または上書き。影響した行数を返す。"""
    if amount is None:
        cur = conn.execute("DELETE FROM total_budget WHERE id = 1")
    else:
        cur = conn.execute(
            """
            INSERT INTO total_budget (id, amount) VALUES (1, ?)
            ON CONFLICT (id)
            DO UPDATE SET amount = excluded.amount, updated_at = CURRENT_TIMESTAMP
            """,
            (amount,),
        )
    return cur.rowcount


def set_category_budget(conn: sqlite3.Connection, category_id: int, amount: int) -> None:
    """カテゴリの月額予算を設定する(既にあれば上書き)。不正な入力は ValueError。"""
    category_id = _validate_category(conn, category_id)
    amount = _validate_amount(amount)
    with conn:
        _write_category_budget(conn, category_id, amount)


def delete_category_budget(conn: sqlite3.Connection, category_id: int) -> bool:
    """カテゴリの予算を削除する(予算なしに戻す)。設定がなければ False。"""
    with conn:
        return _write_category_budget(conn, category_id, None) > 0


def get_total_budget(conn: sqlite3.Connection) -> int | None:
    """全体の月額予算。未設定なら None。"""
    row = conn.execute("SELECT amount FROM total_budget WHERE id = 1").fetchone()
    return None if row is None else row[0]


def set_total_budget(conn: sqlite3.Connection, amount: int) -> None:
    """全体の月額予算を設定する(既にあれば上書き)。不正な入力は ValueError。"""
    amount = _validate_amount(amount)
    with conn:
        _write_total_budget(conn, amount)


def delete_total_budget(conn: sqlite3.Connection) -> bool:
    """全体の予算を削除する。設定がなければ False。"""
    with conn:
        return _write_total_budget(conn, None) > 0


def save_budgets(
    conn: sqlite3.Connection,
    total: int | None,
    category_amounts: Mapping[int, int | None],
) -> None:
    """全体予算とカテゴリ別予算を、1回のトランザクションでまとめて反映する。

    - total: 全体の月額予算。None なら削除
    - category_amounts: {カテゴリ id: 金額}。金額が None ならそのカテゴリの予算を削除。
      含まれないカテゴリは変更しない
    先にすべての値を検証し(不正なら ValueError、何も書き込まない)、
    書き込み中に例外が起きた場合はすべてロールバックして何も変更しない。
    """
    if total is not None:
        total = _validate_amount(total)
    validated = {
        _validate_category(conn, category_id): (None if amount is None else _validate_amount(amount))
        for category_id, amount in category_amounts.items()
    }
    # with conn: 正常終了でコミット、例外ならロールバック(途中の書き込みもすべて取り消す)
    with conn:
        for category_id, amount in validated.items():
            _write_category_budget(conn, category_id, amount)
        _write_total_budget(conn, total)
