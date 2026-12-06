"""集計結果の加工。"""


def change_rate(current: int, previous: int) -> float | None:
    """前期比の増減率(0.1 = +10%)。前期が0なら比較できないので None。"""
    if previous == 0:
        return None
    return (current - previous) / previous
