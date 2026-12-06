"""画面のフォームの初期値(画面側の処理なので ui/ に置く)。"""
from kakeibo.schemas import ExpenseOut


def edit_form_defaults(expense: ExpenseOut) -> dict:
    """編集ダイアログの入力欄の初期値。"""
    return {
        "expense_date": expense.date,
        "amount": expense.amount,
        "category_id": expense.category_id,
        "memo": expense.memo,
    }
