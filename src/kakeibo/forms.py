"""画面のフォームと DB の値の変換。"""

from datetime import date


def form_defaults(expense: dict) -> dict:
    """list_expenses の1行を、編集フォームの初期値に変換する。"""
    return {
        "expense_date": date.fromisoformat(expense["date"]),
        "amount": expense["amount"],
        "category_id": expense["category_id"],
        "memo": expense["memo"],
    }
