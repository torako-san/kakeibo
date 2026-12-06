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


# ---- 予算の入力 ----

def test_parse_budget_inputs_normalizes_and_blank_means_none():
    values, errors = forms.parse_budget_inputs(
        {"total": "１０万", "1": "￥３０，０００", "4": "", "7": "  ", "9": "5000円"}
    )
    assert errors == {"total": "金額は数字で入力してください"}
    values, errors = forms.parse_budget_inputs(
        {"total": "100000", "1": "￥３０，０００", "4": "", "7": "  ", "9": "5000円"}
    )
    assert errors == {}
    assert values == {"total": 100000, "1": 30000, "4": None, "7": None, "9": 5000}


def test_parse_budget_inputs_collects_all_errors():
    values, errors = forms.parse_budget_inputs({"a": "0", "b": "ー100", "c": "1.5", "d": "300"})
    assert set(errors) == {"a", "b", "c"}
    assert "1円以上" in errors["a"] and "マイナス" in errors["b"] and "小数" in errors["c"]
    assert values == {"d": 300}
