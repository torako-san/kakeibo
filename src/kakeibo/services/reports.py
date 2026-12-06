"""集計の読み取り(月のサマリー・カテゴリ別の合計・月別推移)。"""
import sqlite3
from collections.abc import Iterable
from datetime import date

from kakeibo import analytics, db
from kakeibo.errors import ValidationError
from kakeibo.schemas import CategoryTotal, MonthSummary, Trend, TrendPoint, YearMonth
from kakeibo.services.expenses import check_period

# 月別推移の期間: キー → 月数(None は全期間)。表示名は画面側で持つ
TREND_RANGES: dict[str, int | None] = {"6": 6, "12": 12, "all": None}


def month_summary(conn: sqlite3.Connection, month: YearMonth) -> MonthSummary:
    """月の合計・件数と、前月との比較。"""
    current = db.summarize(conn, *month.bounds())
    previous = db.summarize(conn, *month.shift(-1).bounds())
    return MonthSummary(
        month=month,
        total=current["total"],
        count=current["count"],
        previous_total=previous["total"],
        difference=current["total"] - previous["total"],
        change_rate=analytics.change_rate(current["total"], previous["total"]),
    )


def category_totals(
    conn: sqlite3.Connection,
    month: YearMonth | None = None,
    *,
    start: date | str | None = None,
    end: date | str | None = None,
) -> list[CategoryTotal]:
    """カテゴリ別の合計(金額の多い順。同額はカテゴリ id 順)。支出のないカテゴリは含めない。

    month を指定するとその月、start / end を指定するとその期間(両端を含む)、
    どちらも省略すると全期間。month と start / end は同時に指定できない。
    """
    if month is not None and (start is not None or end is not None):
        raise ValidationError({"month": "月と期間(start / end)は同時に指定できません"})
    start, end = month.bounds() if month is not None else check_period(start, end)
    ids = {c["name"]: c["id"] for c in db.list_categories(conn)}
    return [CategoryTotal(ids[name], name, total) for name, total in db.sum_by_category(conn, start, end)]


def monthly_trend(
    conn: sqlite3.Connection,
    range_key: str = "6",
    category_ids: Iterable[int] = (),
    today: date | None = None,
) -> Trend:
    """月別推移。range_key は "6"(直近6か月)・"12"・"all"(全期間)。支出のない月は 0。

    category_ids を指定すると、そのカテゴリ(いずれか)の合計。
    全体予算の線(budget_line)は、カテゴリで絞り込んでいないときだけ値を入れる。
    """
    if range_key not in TREND_RANGES:
        raise ValidationError({"range": f"期間は {' / '.join(TREND_RANGES)} のいずれかです: {range_key!r}"})
    ids = tuple(category_ids)
    totals = db.sum_by_month_in_categories(conn, list(ids))
    points = analytics.monthly_trend(totals, TREND_RANGES[range_key], today or date.today())
    total_budget = db.get_total_budget(conn)
    return Trend(
        range=range_key,
        category_ids=ids,
        points=tuple(TrendPoint(YearMonth.from_date(m), total) for m, total in points),
        total_budget=total_budget,
        budget_line=None if ids else total_budget,
    )
