"""読み取り系のサービス層(kakeibo.services)のテスト。"""
from datetime import date

import pytest

from kakeibo import budget, db
from kakeibo.errors import NotFoundError, ValidationError
from kakeibo.schemas import (
    BudgetStatus, CategoryBudget, CategoryOut, CategoryTotal, ExpenseFilter, ExpenseOut,
    ExpenseTotals, TrendPoint, YearMonth,
)
from kakeibo.services import budgets, categories, expenses, reports

DEC = YearMonth(2026, 12)
NOV = YearMonth(2026, 11)
TODAY = date(2026, 12, 6)
FOOD, TRANSPORT, FUN = 1, 3, 7  # 食費・交通費・娯楽


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    db.init_db(c)
    yield c
    c.close()


@pytest.fixture
def seeded(conn):
    db.add_expense(conn, date(2026, 12, 1), 1000, FOOD, "ランチ")
    db.add_expense(conn, date(2026, 12, 2), 500, TRANSPORT, "電車")
    db.add_expense(conn, date(2026, 12, 3), 3000, FUN, "映画 Lunch")
    db.add_expense(conn, date(2026, 11, 10), 2000, FOOD, "先月のランチ")
    db.add_expense(conn, date(2026, 9, 5), 700, TRANSPORT, "9月")
    db.save_budgets(conn, total=4000, category_amounts={FOOD: 1000, FUN: 2000})
    return conn


# ---- カテゴリ ----

def test_list_categories(conn):
    result = categories.list_categories(conn)
    assert len(result) == 10
    assert result[0] == CategoryOut(1, "食費")
    assert [c.id for c in result] == sorted(c.id for c in result)


def test_get_category(conn):
    assert categories.get_category(conn, FUN) == CategoryOut(FUN, "娯楽")


def test_get_category_not_found(conn):
    with pytest.raises(NotFoundError) as info:
        categories.get_category(conn, 999)
    assert info.value.resource == "category" and info.value.key == 999


# ---- 支出の一覧 ----

def test_list_expenses_all_newest_first(seeded):
    result = expenses.list_expenses(seeded)
    assert [e.memo for e in result] == ["映画 Lunch", "電車", "ランチ", "先月のランチ", "9月"]
    assert result[0] == ExpenseOut(3, date(2026, 12, 3), 3000, FUN, "娯楽", "映画 Lunch")


def test_list_expenses_matches_db(seeded):
    """db.list_expenses と同じ内容(to_dict は db の行と同じ形)。"""
    assert [e.to_dict() for e in expenses.list_expenses(seeded)] == db.list_expenses(seeded)


@pytest.mark.parametrize("flt, memos", [
    (ExpenseFilter(start=date(2026, 12, 1), end=date(2026, 12, 31)), ["映画 Lunch", "電車", "ランチ"]),
    (ExpenseFilter(category_ids=(FOOD,)), ["ランチ", "先月のランチ"]),
    (ExpenseFilter(category_ids=(FOOD, TRANSPORT), end=date(2026, 11, 30)), ["先月のランチ", "9月"]),
    (ExpenseFilter(keyword="lunch"), ["映画 Lunch"]),
    (ExpenseFilter(keyword="ランチ", start=date(2026, 12, 1)), ["ランチ"]),
    (ExpenseFilter(keyword="該当なし"), []),
])
def test_list_expenses_filter(seeded, flt, memos):
    assert [e.memo for e in expenses.list_expenses(seeded, flt)] == memos


def test_summarize_expenses(seeded):
    assert expenses.summarize_expenses(seeded) == ExpenseTotals(total=7200, count=5)
    flt = ExpenseFilter(start=date(2026, 12, 1), end=date(2026, 12, 31), category_ids=(FOOD, FUN))
    assert expenses.summarize_expenses(seeded, flt) == ExpenseTotals(total=4000, count=2)


def test_list_expenses_start_after_end_is_validation_error(seeded):
    flt = ExpenseFilter(start=date(2026, 12, 31), end=date(2026, 12, 1))
    for fn in (expenses.list_expenses, expenses.summarize_expenses):
        with pytest.raises(ValidationError) as info:
            fn(seeded, flt)
        assert set(info.value.errors) == {"end"}


def test_list_expenses_converts_db_value_error(seeded):
    """db.py が出す ValueError(日付の形式)は ValidationError に変換する。"""
    with pytest.raises(ValidationError) as info:
        expenses.list_expenses(seeded, ExpenseFilter(start="2026-13-01"))
    assert set(info.value.errors) == {"start"}
    assert isinstance(info.value.__cause__, ValueError)


# ---- 月のサマリー ----

def test_month_summary(seeded):
    s = reports.month_summary(seeded, DEC)
    assert (s.month, s.total, s.count) == (DEC, 4500, 3)
    assert (s.previous_total, s.difference) == (2000, 2500)
    assert s.change_rate == pytest.approx(1.25)


def test_month_summary_without_previous(seeded):
    s = reports.month_summary(seeded, NOV)
    assert (s.total, s.count, s.previous_total, s.difference, s.change_rate) == (2000, 1, 0, 2000, None)


def test_month_summary_empty(conn):
    s = reports.month_summary(conn, DEC)
    assert (s.total, s.count, s.change_rate) == (0, 0, None)
    assert s.to_dict()["month"] == "2026-12"


# ---- カテゴリ別の合計 ----

def test_category_totals_by_month(seeded):
    assert reports.category_totals(seeded, DEC) == [
        CategoryTotal(FUN, "娯楽", 3000),
        CategoryTotal(FOOD, "食費", 1000),
        CategoryTotal(TRANSPORT, "交通費", 500),
    ]


def test_category_totals_by_period(seeded):
    result = reports.category_totals(seeded, start=date(2026, 9, 1), end=date(2026, 11, 30))
    assert result == [CategoryTotal(FOOD, "食費", 2000), CategoryTotal(TRANSPORT, "交通費", 700)]


def test_category_totals_all(seeded):
    assert [(c.category_name, c.total) for c in reports.category_totals(seeded)] == [
        ("食費", 3000), ("娯楽", 3000), ("交通費", 1200),  # 同額はカテゴリ id 順
    ]


def test_category_totals_month_and_period_conflict(seeded):
    with pytest.raises(ValidationError):
        reports.category_totals(seeded, DEC, start=date(2026, 12, 1))


def test_category_totals_empty_month(seeded):
    assert reports.category_totals(seeded, YearMonth(2026, 1)) == []


# ---- 月別推移 ----

def test_trend_6_months(seeded):
    t = reports.monthly_trend(seeded, "6", today=TODAY)
    assert t.points == (
        TrendPoint(YearMonth(2026, 7), 0), TrendPoint(YearMonth(2026, 8), 0),
        TrendPoint(YearMonth(2026, 9), 700), TrendPoint(YearMonth(2026, 10), 0),
        TrendPoint(NOV, 2000), TrendPoint(DEC, 4500),
    )
    assert (t.range, t.category_ids, t.total_budget, t.budget_line) == ("6", (), 4000, 4000)


def test_trend_12_months(seeded):
    t = reports.monthly_trend(seeded, "12", today=TODAY)
    assert len(t.points) == 12
    assert t.points[0].month == YearMonth(2026, 1) and t.points[-1].month == DEC


def test_trend_all(seeded):
    t = reports.monthly_trend(seeded, "all", today=TODAY)
    assert [p.month for p in t.points] == [YearMonth(2026, m) for m in (9, 10, 11, 12)]


def test_trend_category_filter_has_no_budget_line(seeded):
    """カテゴリで絞り込んだときは、全体予算の線(budget_line)を出さない。"""
    t = reports.monthly_trend(seeded, "6", category_ids=[TRANSPORT], today=TODAY)
    assert [p.total for p in t.points] == [0, 0, 700, 0, 0, 500]
    assert (t.category_ids, t.total_budget, t.budget_line) == ((TRANSPORT,), 4000, None)


def test_trend_without_total_budget(conn):
    t = reports.monthly_trend(conn, "6", today=TODAY)
    assert [p.total for p in t.points] == [0] * 6
    assert (t.total_budget, t.budget_line) == (None, None)


def test_trend_matches_analytics(seeded):
    """analytics.monthly_trend と同じ結果(ロジックを重複させていない)。"""
    from kakeibo import analytics
    expected = analytics.monthly_trend(db.sum_by_month(seeded), None, TODAY)
    t = reports.monthly_trend(seeded, "all", today=TODAY)
    assert [(p.month.first_day, p.total) for p in t.points] == expected


@pytest.mark.parametrize("key", ["7", "", "ALL", None])
def test_trend_invalid_range(seeded, key):
    with pytest.raises(ValidationError) as info:
        reports.monthly_trend(seeded, key, today=TODAY)
    assert set(info.value.errors) == {"range"}


def test_trend_ranges_constant():
    assert reports.TREND_RANGES == {"6": 6, "12": 12, "all": None}


# ---- 予算 ----

def test_budget_settings(seeded):
    s = budgets.get_budget_settings(seeded)
    assert s.total == 4000
    assert s.categories == (CategoryBudget(FOOD, "食費", 1000), CategoryBudget(FUN, "娯楽", 2000))
    assert [c.to_dict() for c in s.categories] == db.list_category_budgets(seeded)


def test_budget_overview(seeded):
    o = budgets.budget_overview(seeded, DEC)
    assert o.month == DEC
    assert o.total == BudgetStatus.from_status(budget.evaluate(4500, 4000))
    assert o.total.level is budget.Level.OVER and o.total.over == 500
    assert [(c.category_id, c.category_name) for c in o.categories] == [(FOOD, "食費"), (FUN, "娯楽")]
    food, fun = (c.status for c in o.categories)
    assert (food.spent, food.budget, food.percent, food.level) == (1000, 1000, 100, budget.Level.WARNING)
    assert (fun.spent, fun.over, fun.level) == (3000, 1000, budget.Level.OVER)


def test_budget_overview_other_month(seeded):
    o = budgets.budget_overview(seeded, NOV)
    assert o.total.spent == 2000 and o.total.level is budget.Level.OK
    assert [(c.category_name, c.status.spent) for c in o.categories] == [("食費", 2000), ("娯楽", 0)]


def test_budget_overview_without_budgets(conn):
    o = budgets.budget_overview(conn, DEC)
    assert (o.total, o.categories) == (None, ())
    assert o.to_dict() == {"month": "2026-12", "total": None, "categories": []}


def test_budget_overview_to_dict(seeded):
    d = budgets.budget_overview(seeded, DEC).to_dict()
    assert d["total"]["level"] == "over"
    assert d["categories"][0] == {
        "category_id": FOOD, "category_name": "食費",
        "status": {"spent": 1000, "budget": 1000, "level": "warning", "percent": 100,
                   "remaining": 0, "over": 0, "progress": 1.0},
    }
