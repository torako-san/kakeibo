from datetime import date

from kakeibo import forms


def test_form_defaults_converts_db_row():
    expense = {
        "id": 5, "date": "2026-12-03", "amount": 1200, "category_id": 3,
        "category_name": "交通費", "memo": "バス",
    }
    assert forms.form_defaults(expense) == {
        "expense_date": date(2026, 12, 3),
        "amount": 1200,
        "category_id": 3,
        "memo": "バス",
    }


def test_form_defaults_empty_memo():
    expense = {"id": 1, "date": "2026-01-31", "amount": 1, "category_id": 1, "memo": ""}
    assert forms.form_defaults(expense)["memo"] == ""
