"""db.py に足りない SQL(db.py と同じ層。db.py は変更しない方針のため、ここに置く)。

- 複数行の書き込みを1トランザクションで行う処理(db.py の各関数は呼ぶたびにコミットするため)
- ID で1件を取る処理
SQL はプレースホルダだけで組み立てる。
"""
import sqlite3
from collections.abc import Iterable


def get_expense(conn: sqlite3.Connection, expense_id: int) -> dict | None:
    """支出を1件返す(db.list_expenses の行と同じ形)。なければ None。"""
    row = conn.execute(
        """
        SELECT e.id, e.date, e.amount, e.category_id,
               c.name AS category_name, e.memo
        FROM expenses e
        JOIN categories c ON c.id = e.category_id
        WHERE e.id = ?
        """,
        (expense_id,),
    ).fetchone()
    return None if row is None else dict(row)


def delete_expenses(conn: sqlite3.Connection, expense_ids: Iterable[int]) -> int:
    """支出をまとめて削除し、実際に削除した件数を返す。存在しない ID は数えない。

    1回のトランザクションで行い、途中で失敗したらすべて取り消す(1件も削除しない)。
    """
    params = [(expense_id,) for expense_id in expense_ids]
    if not params:
        return 0
    with conn:
        cur = conn.executemany("DELETE FROM expenses WHERE id = ?", params)
    return cur.rowcount
