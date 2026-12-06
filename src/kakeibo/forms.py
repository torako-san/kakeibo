"""画面のフォームと DB の値の変換(互換用)。

新しいコードでは使わない:
- 入力の検証は kakeibo.services.validation(parse_budget_inputs はそれを呼ぶだけ)
- 編集フォームの初期値は kakeibo.ui.forms.edit_form_defaults
既存のテスト(tests/test_forms.py)のために残している。
"""

from collections.abc import Mapping
from datetime import date
from typing import TypeVar

from kakeibo.services import validation

K = TypeVar("K")


def form_defaults(expense: dict) -> dict:
    """list_expenses の1行を、編集フォームの初期値に変換する。"""
    return {
        "expense_date": date.fromisoformat(expense["date"]),
        "amount": expense["amount"],
        "category_id": expense["category_id"],
        "memo": expense["memo"],
    }


def parse_budget_inputs(raw: Mapping[K, str | None]) -> tuple[dict[K, int | None], dict[K, str]]:
    """予算フォームの入力をまとめて正規化する。

    空欄(空白のみを含む)は None(予算なし)。それ以外は money.parse_amount で整数にする。
    戻り値は (正しく読めた値, {キー: エラー文言})。エラーが1つでもあれば保存しない想定。
    """
    values: dict[K, int | None] = {}
    errors: dict[K, str] = {}
    for key, text in raw.items():
        try:
            values[key] = validation.optional_amount(text)
        except ValueError as e:
            errors[key] = str(e)
    return values, errors
