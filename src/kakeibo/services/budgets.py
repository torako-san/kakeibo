"""予算の読み取り(設定値と、月ごとの使用状況)と保存。"""
import sqlite3
from datetime import date

from kakeibo import budget, db
from kakeibo.errors import storage_errors, value_errors_as
from kakeibo.schemas import (
    BudgetIn, BudgetOverview, BudgetSettings, BudgetStatus, CategoryBudget, CategoryBudgetStatus,
    YearMonth,
)
from kakeibo.services import categories, validation

# ValidationError の項目名
TOTAL_FIELD = "total"


def category_field(category_id: int) -> str:
    """カテゴリ別予算の項目名(例: "categories.7")。"""
    return f"categories.{category_id}"


def get_budget_settings(conn: sqlite3.Connection) -> BudgetSettings:
    """全体予算と、カテゴリ別予算(設定したカテゴリだけ、カテゴリ id 順)。"""
    return BudgetSettings(
        total=db.get_total_budget(conn),
        categories=tuple(CategoryBudget(**b) for b in db.list_category_budgets(conn)),
    )


def budget_overview(conn: sqlite3.Connection, month: YearMonth) -> BudgetOverview:
    """month の使用額と予算から、全体とカテゴリごとの状態を判定する(判定は kakeibo.budget)。"""
    settings = get_budget_settings(conn)
    start, end = month.bounds()
    spent_by_category = dict(db.sum_by_category(conn, start, end))
    total = None
    if settings.total is not None:
        spent = db.summarize(conn, start, end)["total"]
        total = BudgetStatus.from_status(budget.evaluate(spent, settings.total))
    statuses = budget.evaluate_categories(
        [c.to_dict() for c in settings.categories], spent_by_category
    )
    return BudgetOverview(
        month=month,
        total=total,
        categories=tuple(
            CategoryBudgetStatus(c.category_id, c.category_name, BudgetStatus.from_status(s))
            for c, (_, s) in zip(settings.categories, statuses, strict=True)
        ),
    )


def save_budgets(
    conn: sqlite3.Connection, data: BudgetIn, month: YearMonth | None = None
) -> BudgetOverview:
    """全体予算とカテゴリ別予算を保存し、month(省略時は今月)の予算の状態を返す。

    金額は整数または文字列。None・空白は予算なし(削除)。data.categories に含まれない
    カテゴリは変更しない。すべての項目を確認し、エラーは1つの ValidationError にまとめる
    (何も保存しない)。保存は db.save_budgets の1トランザクションで行う。
    """
    errors = validation.ErrorCollector()
    total = errors.check(TOTAL_FIELD, validation.optional_amount, data.total)
    known = {c.id for c in categories.list_categories(conn)}
    amounts: dict[int, int | None] = {}
    for category_id, raw in data.categories.items():
        amounts[category_id] = errors.check(
            category_field(category_id), validation.optional_amount, raw
        )
        if category_id not in known:
            errors.add(category_field(category_id), f"存在しないカテゴリです: {category_id!r}")
    errors.raise_if_any()

    # db.py も検証する。ここで ValueError になるのは、検証の直後にカテゴリが消えた場合だけ
    with storage_errors(), value_errors_as("categories"):
        db.save_budgets(conn, total=total, category_amounts=amounts)
    return budget_overview(conn, month or YearMonth.from_date(date.today()))
