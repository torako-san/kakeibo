import pytest

from kakeibo import budget
from kakeibo.budget import Level


@pytest.mark.parametrize(
    "spent, limit, level, percent, remaining, over",
    [
        (0, 1000, Level.OK, 0, 1000, 0),          # 0円使用
        (799, 1000, Level.OK, 79, 201, 0),        # 80% 未満
        (800, 1000, Level.WARNING, 80, 200, 0),   # ちょうど80% → 注意
        (999, 1000, Level.WARNING, 99, 1, 0),
        (1000, 1000, Level.WARNING, 100, 0, 0),   # ちょうど100% → まだ超過ではない
        (1001, 1000, Level.OVER, 100, 0, 1),      # 100% 超 → 超過
        (2500, 1000, Level.OVER, 250, 0, 1500),
    ],
)
def test_evaluate(spent, limit, level, percent, remaining, over):
    s = budget.evaluate(spent, limit)
    assert (s.level, s.percent, s.remaining, s.over) == (level, percent, remaining, over)
    assert (s.spent, s.budget) == (spent, limit)


def test_evaluate_80_percent_without_float_error():
    # 0.8 * 3 のような浮動小数点の誤差で境界がずれないこと
    assert budget.evaluate(12, 15).level is Level.WARNING   # ちょうど80%
    assert budget.evaluate(11, 15).level is Level.OK
    big = 10**15 + 5
    assert budget.evaluate(big * 4, big * 5).level is Level.WARNING
    assert budget.evaluate(big * 4 - 1, big * 5).level is Level.OK
    assert budget.evaluate(big * 5, big * 5).level is Level.WARNING
    assert budget.evaluate(big * 5 + 1, big * 5).level is Level.OVER


def test_evaluate_without_budget():
    s = budget.evaluate(1200, None)
    assert s.level is Level.NONE
    assert (s.budget, s.percent, s.remaining, s.over, s.progress) == (None, None, None, 0, None)


@pytest.mark.parametrize(
    "spent, limit, progress",
    [(0, 1000, 0.0), (250, 1000, 0.25), (1000, 1000, 1.0), (3000, 1000, 1.0)],
)
def test_progress_is_clamped(spent, limit, progress):
    assert budget.evaluate(spent, limit).progress == pytest.approx(progress)


@pytest.mark.parametrize("limit", [0, -100])
def test_evaluate_rejects_non_positive_budget(limit):
    with pytest.raises(ValueError):
        budget.evaluate(100, limit)


def test_evaluate_categories_only_budgeted_in_given_order():
    budgets = [
        {"category_id": 1, "category_name": "食費", "amount": 1000},
        {"category_id": 4, "category_name": "住居", "amount": 50000},
        {"category_id": 7, "category_name": "娯楽", "amount": 2000},
    ]
    spent = {"食費": 900, "娯楽": 3000, "交通費": 500}  # 交通費は予算なしなので出さない
    result = budget.evaluate_categories(budgets, spent)
    assert [(name, s.spent, s.level) for name, s in result] == [
        ("食費", 900, Level.WARNING),
        ("住居", 0, Level.OK),          # 使用なしは0円
        ("娯楽", 3000, Level.OVER),
    ]
