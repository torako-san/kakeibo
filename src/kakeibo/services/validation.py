"""入力の検証。画面のフォームでも API でも同じ処理を使う。

金額は整数または文字列(「１２３４」「￥1,234」など)を受け取り、money.parse_amount で正規化する。
複数の項目のエラーは ErrorCollector で集め、最後に1つの ValidationError にまとめる。
"""
from collections.abc import Callable
from typing import TypeVar

from kakeibo import money
from kakeibo.errors import ValidationError

T = TypeVar("T")


def amount(value: int | str | None) -> int:
    """金額(1円以上の整数)。不正なら ValueError(money.AmountError)。文言はそのまま利用者に見せられる。"""
    return money.parse_amount(value)


def optional_amount(value: int | str | None) -> int | None:
    """空欄(None・空白のみ)は None(設定なし)、それ以外は amount() と同じ。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return amount(value)


class ErrorCollector:
    """項目ごとのエラーを集める。項目の順は、エラーを見つけた順。"""

    def __init__(self) -> None:
        self.errors: dict[str, str] = {}

    def add(self, field: str, reason: str) -> None:
        """エラーを記録する。同じ項目は最初のエラーだけを残す。"""
        self.errors.setdefault(field, reason)

    def check(self, field: str, func: Callable[..., T], *args: object) -> T | None:
        """func(*args) を呼び、ValueError なら項目 field のエラーとして記録して None を返す。"""
        try:
            return func(*args)
        except ValueError as e:
            self.add(field, str(e))
            return None

    def raise_if_any(self) -> None:
        """エラーがあれば、まとめて ValidationError にする。"""
        if self.errors:
            raise ValidationError(self.errors)
