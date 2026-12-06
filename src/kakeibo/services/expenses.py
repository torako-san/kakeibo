"""支出の読み取り・登録・編集・削除。"""
import sqlite3
from collections.abc import Iterable
from datetime import date

from kakeibo import db, db_ext
from kakeibo.errors import NotFoundError, ValidationError, storage_errors, value_errors_as
from kakeibo.schemas import ExpenseFilter, ExpenseIn, ExpenseOut, ExpenseTotals
from kakeibo.services import categories, validation


def _as_date(value: date | str | None) -> date | None:
    """date はそのまま、"YYYY-MM-DD" の文字列は date にする(API から文字列で来る場合のため)。"""
    if value is None or isinstance(value, date):
        return value
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        raise ValueError(f"日付は YYYY-MM-DD 形式で指定してください: {value!r}") from None


def check_period(
    start: date | str | None, end: date | str | None
) -> tuple[date | None, date | None]:
    """期間を date にして確認する。形式が不正、または開始日が終了日より後なら ValidationError。"""
    with value_errors_as("start"):
        start = _as_date(start)
    with value_errors_as("end"):
        end = _as_date(end)
    if start is not None and end is not None and start > end:
        raise ValidationError({"end": "終了日は開始日以降にしてください"})
    return start, end


def _db_filters(flt: ExpenseFilter | None) -> dict:
    """ExpenseFilter を確認し、db.list_expenses / db.summarize の引数にする。"""
    flt = flt or ExpenseFilter()
    start, end = check_period(flt.start, flt.end)
    return dict(start=start, end=end, category_ids=list(flt.category_ids), keyword=flt.keyword)


def list_expenses(conn: sqlite3.Connection, flt: ExpenseFilter | None = None) -> list[ExpenseOut]:
    """支出一覧を新しい順(日付・登録順)に返す。"""
    return [ExpenseOut.from_row(r) for r in db.list_expenses(conn, **_db_filters(flt))]


def summarize_expenses(conn: sqlite3.Connection, flt: ExpenseFilter | None = None) -> ExpenseTotals:
    """絞り込み条件に合う支出の合計と件数。"""
    result = db.summarize(conn, **_db_filters(flt))
    return ExpenseTotals(total=result["total"], count=result["count"])


def get_expense(conn: sqlite3.Connection, expense_id: int) -> ExpenseOut:
    """支出を1件返す。なければ NotFoundError。"""
    row = db_ext.get_expense(conn, expense_id)
    if row is None:
        raise NotFoundError("expense", expense_id)
    return ExpenseOut.from_row(row)


# ---- 書き込み ----

def _required_date(value: date | str | None) -> date:
    if value is None:
        raise ValueError("日付を入力してください")
    return _as_date(value)


def _validate(conn: sqlite3.Connection, data: ExpenseIn) -> tuple[date, int, int, str, str]:
    """入力を検証して (日付, 金額, カテゴリ id, カテゴリ名, メモ) にする。

    すべての項目を確認し、エラーは1つの ValidationError にまとめる(項目の順は date, amount,
    category_id, memo)。
    """
    errors = validation.ErrorCollector()
    expense_date = errors.check("date", _required_date, data.date)
    amount = errors.check("amount", validation.amount, data.amount)
    names = {c.id: c.name for c in categories.list_categories(conn)}
    if data.category_id not in names:
        errors.add("category_id", f"存在しないカテゴリです: {data.category_id!r}")
    memo = "" if data.memo is None else data.memo
    if not isinstance(memo, str):
        errors.add("memo", "メモは文字列で入力してください")
    errors.raise_if_any()
    return expense_date, amount, data.category_id, names[data.category_id], memo


def create_expense(conn: sqlite3.Connection, data: ExpenseIn) -> ExpenseOut:
    """支出を検証して登録し、保存した支出を返す。"""
    expense_date, amount, category_id, category_name, memo = _validate(conn, data)
    # db.py も検証する。ここで ValueError になるのは、検証の直後にカテゴリが消えた場合だけ
    with storage_errors(), value_errors_as("category_id"):
        new_id = db.add_expense(conn, expense_date, amount, category_id, memo)
    return ExpenseOut(new_id, expense_date, amount, category_id, category_name, memo)


def update_expense(conn: sqlite3.Connection, expense_id: int, data: ExpenseIn) -> ExpenseOut:
    """支出を検証して更新し、保存した支出を返す。

    入力の検証が先(不正なら ValidationError)。対象がなければ NotFoundError。
    """
    expense_date, amount, category_id, category_name, memo = _validate(conn, data)
    with storage_errors(), value_errors_as("category_id"):
        updated = db.update_expense(conn, expense_id, expense_date, amount, category_id, memo)
    if not updated:
        raise NotFoundError("expense", expense_id)
    return ExpenseOut(expense_id, expense_date, amount, category_id, category_name, memo)


def delete_expenses(conn: sqlite3.Connection, expense_ids: Iterable[int]) -> int:
    """支出をまとめて削除し、実際に削除した件数を返す。

    存在しない ID はエラーにせず、件数に数えない。1つのトランザクションで行い、
    途中で失敗したら1件も削除しない(StorageError)。
    """
    with storage_errors():
        return db_ext.delete_expenses(conn, expense_ids)
