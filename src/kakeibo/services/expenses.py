"""支出の読み取り。"""
import sqlite3
from datetime import date

from kakeibo import db
from kakeibo.errors import ValidationError, value_errors_as
from kakeibo.schemas import ExpenseFilter, ExpenseOut, ExpenseTotals


def _as_date(value: date | str | None) -> date | None:
    """date はそのまま、"YYYY-MM-DD" の文字列は date にする(API から文字列で来る場合のため)。"""
    if value is None or isinstance(value, date):
        return value
    return date.fromisoformat(value)  # 不正なら ValueError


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
