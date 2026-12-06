"""カテゴリの読み取り。"""
import sqlite3

from kakeibo import db
from kakeibo.errors import NotFoundError
from kakeibo.schemas import CategoryOut


def list_categories(conn: sqlite3.Connection) -> list[CategoryOut]:
    """カテゴリ一覧(id 順)。"""
    return [CategoryOut(c["id"], c["name"]) for c in db.list_categories(conn)]


def get_category(conn: sqlite3.Connection, category_id: int) -> CategoryOut:
    """カテゴリを1件返す。なければ NotFoundError。"""
    for c in list_categories(conn):
        if c.id == category_id:
            return c
    raise NotFoundError("category", category_id)
