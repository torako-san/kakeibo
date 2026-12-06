"""入力の検証(kakeibo.services.validation)と、画面のフォーム初期値(kakeibo.ui.forms)のテスト。"""
from datetime import date

import pytest

from kakeibo.errors import ValidationError
from kakeibo.schemas import ExpenseOut
from kakeibo.services import validation
from kakeibo.ui import forms as ui_forms


@pytest.mark.parametrize("raw, expected", [
    ("１２３４", 1234), ("￥1,234", 1234), ("1234円", 1234), (1234, 1234),
])
def test_amount(raw, expected):
    assert validation.amount(raw) == expected


@pytest.mark.parametrize("raw", [None, "", "  ", "　"])
def test_optional_amount_blank_is_none(raw):
    assert validation.optional_amount(raw) is None


def test_optional_amount_parses():
    assert validation.optional_amount("￥３０，０００") == 30000


def test_optional_amount_invalid():
    with pytest.raises(ValueError, match="1円以上"):
        validation.optional_amount("0")


def test_collector_collects_in_order_and_raises_once():
    errors = validation.ErrorCollector()
    assert errors.check("a", validation.amount, "0") is None
    assert errors.check("b", validation.amount, "12") == 12
    assert errors.check("c", validation.amount, "x") is None
    errors.add("d", "理由")
    with pytest.raises(ValidationError) as info:
        errors.raise_if_any()
    assert list(info.value.errors) == ["a", "c", "d"]


def test_collector_keeps_first_error_per_field():
    errors = validation.ErrorCollector()
    errors.add("a", "1つ目")
    errors.add("a", "2つ目")
    assert errors.errors == {"a": "1つ目"}


def test_collector_without_errors_does_not_raise():
    validation.ErrorCollector().raise_if_any()


def test_collector_does_not_hide_other_exceptions():
    with pytest.raises(KeyError):
        validation.ErrorCollector().check("a", {}.__getitem__, "x")


def test_edit_form_defaults():
    e = ExpenseOut(5, date(2026, 12, 3), 1200, 3, "交通費", "バス")
    assert ui_forms.edit_form_defaults(e) == {
        "expense_date": date(2026, 12, 3), "amount": 1200, "category_id": 3, "memo": "バス",
    }
