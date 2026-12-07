"""複数のルーターで使うクエリの受け取り方。値の中身の検証はサービス層で行う。"""
from datetime import date
from typing import Annotated

from fastapi import Query

from kakeibo.schemas import ExpenseFilter, YearMonth

DateQuery = Annotated[
    str | None,
    Query(description="YYYY-MM-DD", json_schema_extra={"format": "date"}, examples=["2026-12-01"]),
]
MonthQuery = Annotated[str | None, Query(description="YYYY-MM(省略で今月)", examples=["2026-12"])]
CategoryIdsQuery = Annotated[
    list[int], Query(description="カテゴリ ID(複数は category_ids=1&category_ids=3)"),
]


def month_or_this_month(month: str | None) -> YearMonth:
    """"YYYY-MM" を YearMonth にする(省略時は今月)。不正なら ValidationError(項目 "month")。"""
    return YearMonth.from_date(date.today()) if month is None else YearMonth.parse(month)


def expense_filter(
    start: DateQuery = None,
    end: DateQuery = None,
    category_ids: CategoryIdsQuery = [],  # noqa: B006(FastAPI はリクエストごとに値を作る)
    keyword: Annotated[str, Query(description="メモの部分一致")] = "",
) -> ExpenseFilter:
    """支出の絞り込み条件(GET /api/expenses と GET /api/csv/export で共通)。"""
    # 画面(Streamlit 版)と同じく、キーワードの前後の空白は無視する
    return ExpenseFilter(start=start, end=end, category_ids=tuple(category_ids),
                         keyword=keyword.strip())
