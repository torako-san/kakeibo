"""API のテストで共通に使う部品。"""
from datetime import date

from kakeibo import db, period

THIS_MONTH = period.shift_month(date.today(), 0)
LAST_MONTH = period.shift_month(THIS_MONTH, -1)
WRITE = {"X-Kakeibo-Client": "web"}  # 書き込み系に必須のヘッダー
BASE_URL = "http://127.0.0.1"
FOOD, TRANSPORT, FUN = 1, 3, 7  # 食費・交通費・娯楽


def ym(month: date) -> str:
    return f"{month.year:04d}-{month.month:02d}"


def seed(path) -> dict[str, int]:
    """当月3件・前月1件を入れ、{メモ: id} を返す。"""
    conn = db.connect(path)
    db.init_db(conn)
    ids = {
        "ランチ": db.add_expense(conn, THIS_MONTH, 1000, FOOD, "ランチ"),
        "電車": db.add_expense(conn, THIS_MONTH.replace(day=2), 500, TRANSPORT, "電車"),
        "映画 Lunch": db.add_expense(conn, THIS_MONTH.replace(day=3), 3000, FUN, "映画 Lunch"),
        "先月のランチ": db.add_expense(conn, LAST_MONTH, 2000, FOOD, "先月のランチ"),
    }
    conn.close()
    return ids


def stored(path) -> list[dict]:
    conn = db.connect(path)
    try:
        return db.list_expenses(conn)
    finally:
        conn.close()


def add_trigger(path, sql: str) -> None:
    """テスト用: 書き込みを失敗させるトリガーを作る。"""
    conn = db.connect(path)
    conn.execute(sql)
    conn.commit()
    conn.close()
