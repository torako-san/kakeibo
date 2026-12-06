"""予算に対する使用状況の計算(純粋関数)。"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from enum import Enum

# 注意にする使用率(80%)。浮動小数点の誤差を避けるため分数で持つ
WARNING_NUMERATOR, WARNING_DENOMINATOR = 4, 5


class Level(str, Enum):
    NONE = "none"        # 予算なし
    OK = "ok"            # 80% 未満
    WARNING = "warning"  # 80% 以上 100% 以下
    OVER = "over"        # 100% 超


@dataclass(frozen=True)
class BudgetStatus:
    spent: int
    budget: int | None
    level: Level
    percent: int | None      # 使用率(%、切り捨て)。予算なしは None
    remaining: int | None    # 残り(超過時は 0)。予算なしは None
    over: int                # 超過額(超過していなければ 0)
    progress: float | None   # 進捗バー用(0.0〜1.0 に丸める)。予算なしは None


def evaluate(spent: int, budget: int | None) -> BudgetStatus:
    """使用額 spent と月額予算 budget から状況を判定する。

    使用率 80% 以上で注意、100% を超えたら超過(ちょうど 100% は注意)。
    判定は整数で行い、浮動小数点の誤差で境界がずれないようにする。
    """
    if budget is None:
        return BudgetStatus(spent, None, Level.NONE, None, None, 0, None)
    if budget <= 0:
        raise ValueError(f"予算は1円以上である必要があります: {budget}")

    if spent > budget:
        level = Level.OVER
    elif spent * WARNING_DENOMINATOR >= budget * WARNING_NUMERATOR:
        level = Level.WARNING
    else:
        level = Level.OK
    return BudgetStatus(
        spent=spent,
        budget=budget,
        level=level,
        percent=spent * 100 // budget,
        remaining=max(budget - spent, 0),
        over=max(spent - budget, 0),
        progress=min(spent / budget, 1.0),
    )


def evaluate_categories(
    budgets: Iterable[Mapping], spent_by_category: Mapping[str, int]
) -> list[tuple[str, BudgetStatus]]:
    """予算が設定されたカテゴリだけを、budgets の順で判定する。

    budgets: db.list_category_budgets の戻り値
    spent_by_category: {カテゴリ名: 使用額}(db.sum_by_category の結果を dict にしたもの)
    """
    return [
        (b["category_name"], evaluate(spent_by_category.get(b["category_name"], 0), b["amount"]))
        for b in budgets
    ]
