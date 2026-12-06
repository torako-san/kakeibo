from typing import Annotated, Literal

from fastapi import APIRouter, Query

from kakeibo.api import models
from kakeibo.api.deps import OpenDb
from kakeibo.api.params import CategoryIdsQuery, DateQuery, MonthQuery, month_or_this_month
from kakeibo.services import reports

router = APIRouter(prefix="/reports", tags=["reports"])
ERRORS = {422: {"model": models.ErrorResponse}}


@router.get("/month-summary", response_model=models.MonthSummary, responses=ERRORS)
def month_summary(open_db: OpenDb, month: MonthQuery = None) -> dict:
    """月の合計・件数と、前月比。"""
    ym = month_or_this_month(month)
    with open_db() as conn:
        return reports.month_summary(conn, ym).to_dict()


@router.get("/category-totals", response_model=list[models.CategoryTotal], responses=ERRORS)
def category_totals(
    open_db: OpenDb,
    month: Annotated[str | None, Query(description="YYYY-MM。start / end と同時には指定できない")] = None,
    start: DateQuery = None,
    end: DateQuery = None,
) -> list[dict]:
    """カテゴリ別の合計(多い順)。month、または start / end。どちらも省略で全期間。"""
    ym = None if month is None else month_or_this_month(month)
    with open_db() as conn:
        return [c.to_dict() for c in reports.category_totals(conn, ym, start=start, end=end)]


@router.get("/trend", response_model=models.Trend, responses=ERRORS)
def trend(
    open_db: OpenDb,
    range_key: Annotated[Literal["6", "12", "all"], Query(alias="range")] = "6",
    category_ids: CategoryIdsQuery = [],  # noqa: B006
) -> dict:
    """月別推移(今月まで)。支出のない月は 0。"""
    with open_db() as conn:
        return reports.monthly_trend(conn, range_key, category_ids).to_dict()
