"""集計結果の加工(純粋関数)。"""

from collections.abc import Iterable
from datetime import date

from kakeibo import period


def change_rate(current: int, previous: int) -> float | None:
    """前期比の増減率(0.1 = +10%)。前期が0なら比較できないので None。"""
    if previous == 0:
        return None
    return (current - previous) / previous


# ---- 月別推移 ----

def month_range(start: date, end: date) -> list[date]:
    """start の月から end の月まで(両端を含む)の各月の1日。start が後なら空。"""
    months = []
    current, last = period.shift_month(start, 0), period.shift_month(end, 0)
    while current <= last:
        months.append(current)
        current = period.shift_month(current, 1)
    return months


def _month_of(key: str) -> date:
    """'YYYY-MM'(db.sum_by_month の形式)を、その月の1日にする。"""
    year, month = key.split("-")
    return date(int(year), int(month), 1)


def fill_months(totals: Iterable[tuple[str, int]], start: date, end: date) -> list[tuple[date, int]]:
    """月別合計を start〜end の各月に並べ直す。支出のない月は 0、範囲外の月は捨てる。

    totals: db.sum_by_month の戻り値 [('YYYY-MM', 合計), ...]
    """
    by_month = {_month_of(key): total for key, total in totals}
    return [(m, by_month.get(m, 0)) for m in month_range(start, end)]


def monthly_trend(
    totals: Iterable[tuple[str, int]], months: int | None, today: date
) -> list[tuple[date, int]]:
    """推移グラフ用に、期間を切り出して抜けた月を 0 で埋める。

    - months=N: 今月を含む直近 N か月
    - months=None(全期間): 最初に支出がある月から、今月(今月より後の支出があればその月)まで。
      今月は必ず含める。支出が1件もなければ今月だけ
    """
    totals = list(totals)
    this_month = period.shift_month(today, 0)
    if months is None:
        data_months = [_month_of(key) for key, _ in totals] + [this_month]
        start, end = min(data_months), max(data_months)
    else:
        if months <= 0:
            raise ValueError(f"月数は1以上で指定してください: {months}")
        start, end = period.shift_month(this_month, -(months - 1)), this_month
    return fill_months(totals, start, end)


def month_label(month: date) -> str:
    """グラフ表示用の年月(例: 2026年12月)。"""
    return f"{month.year}年{month.month}月"
