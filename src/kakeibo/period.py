"""月単位の期間計算。"""

import calendar
from datetime import date


def shift_month(month: date, n: int) -> date:
    """month から n か月ずらした月の1日を返す(n は負でもよい)。"""
    index = month.year * 12 + (month.month - 1) + n
    return date(index // 12, index % 12 + 1, 1)


def month_bounds(month: date) -> tuple[date, date]:
    """month を含む月の初日と末日を返す。"""
    last_day = calendar.monthrange(month.year, month.month)[1]
    return month.replace(day=1), month.replace(day=last_day)
