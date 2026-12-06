"""予算の読み取り(設定値と、月ごとの使用状況)。"""
import sqlite3

from kakeibo import budget, db
from kakeibo.schemas import (
    BudgetOverview, BudgetSettings, BudgetStatus, CategoryBudget, CategoryBudgetStatus, YearMonth,
)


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
