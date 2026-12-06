"""サービス層の土台(config・errors・schemas・db_session)のテスト。"""
import json
import sqlite3
import threading
from datetime import date

import pytest

from kakeibo import budget, config, db, db_session, errors, schemas
from kakeibo.schemas import YearMonth

# ---- config ----


def test_db_path_default():
    assert config.db_path() == "data/kakeibo.db"


def test_db_path_from_env(monkeypatch):
    monkeypatch.setenv("KAKEIBO_DB", "/tmp/a.db")
    assert config.db_path() == "/tmp/a.db"


def test_db_path_legacy_env_still_works(monkeypatch):
    """これまでの KAKEIBO_DB_PATH も使える(既存のテストや手順を変えないため)。"""
    monkeypatch.setenv("KAKEIBO_DB_PATH", "/tmp/legacy.db")
    assert config.db_path() == "/tmp/legacy.db"


def test_db_path_new_env_wins(monkeypatch):
    monkeypatch.setenv("KAKEIBO_DB", "/tmp/new.db")
    monkeypatch.setenv("KAKEIBO_DB_PATH", "/tmp/legacy.db")
    assert config.db_path() == "/tmp/new.db"


def test_db_path_empty_env_is_ignored(monkeypatch):
    monkeypatch.setenv("KAKEIBO_DB", "")
    assert config.db_path() == "data/kakeibo.db"


# ---- errors ----


def test_validation_error_holds_multiple_fields():
    e = errors.ValidationError({"amount": "1円以上で入力してください", "date": "日付が不正です"})
    assert e.errors == {"amount": "1円以上で入力してください", "date": "日付が不正です"}
    assert "amount" in str(e) and "date" in str(e)
    assert isinstance(e, errors.KakeiboError)


def test_validation_error_is_not_value_error():
    """サービス層の例外は、db.py などの ValueError と区別できる。"""
    assert not isinstance(errors.ValidationError({"x": "y"}), ValueError)


def test_validation_error_copies_dict():
    source = {"x": "y"}
    e = errors.ValidationError(source)
    source["z"] = "w"
    assert e.errors == {"x": "y"}


def test_validation_error_requires_fields():
    with pytest.raises(ValueError):
        errors.ValidationError({})


def test_not_found_error():
    e = errors.NotFoundError("category", 99)
    assert (e.resource, e.key) == ("category", 99)
    assert "99" in str(e)
    assert isinstance(e, errors.KakeiboError)


def test_value_errors_as_converts_value_error():
    with pytest.raises(errors.ValidationError) as info:
        with errors.value_errors_as("start"):
            raise ValueError("日付が不正です")
    assert info.value.errors == {"start": "日付が不正です"}
    assert isinstance(info.value.__cause__, ValueError)


def test_value_errors_as_passes_other_errors():
    with pytest.raises(KeyError):
        with errors.value_errors_as("start"):
            raise KeyError("x")


# ---- schemas: YearMonth ----


def test_year_month_basics():
    ym = YearMonth(2026, 12)
    assert str(ym) == "2026-12"
    assert ym.first_day == date(2026, 12, 1)
    assert ym.last_day == date(2026, 12, 31)
    assert ym.bounds() == (date(2026, 12, 1), date(2026, 12, 31))
    assert ym.shift(1) == YearMonth(2027, 1)
    assert ym.shift(-12) == YearMonth(2025, 12)


def test_year_month_conversions():
    assert YearMonth.from_date(date(2024, 2, 29)) == YearMonth(2024, 2)
    assert YearMonth.parse("2024-02") == YearMonth(2024, 2)
    assert YearMonth(2024, 2).last_day == date(2024, 2, 29)
    assert YearMonth(2024, 1) < YearMonth(2024, 2) < YearMonth(2025, 1)


@pytest.mark.parametrize("text", ["2024-13", "2024-00", "2024/01", "24-01", "2024-1", "", "abcd-ef"])
def test_year_month_parse_rejects_invalid(text):
    with pytest.raises(errors.ValidationError) as info:
        YearMonth.parse(text)
    assert "month" in info.value.errors


@pytest.mark.parametrize("year, month", [(2024, 0), (2024, 13), (0, 1)])
def test_year_month_rejects_invalid_values(year, month):
    with pytest.raises(errors.ValidationError):
        YearMonth(year, month)


# ---- schemas: to_dict ----


def test_to_dict_is_json_ready():
    expense = schemas.ExpenseOut(
        id=1, date=date(2026, 12, 3), amount=1200, category_id=1, category_name="食費", memo="昼"
    )
    assert expense.to_dict() == {
        "id": 1, "date": "2026-12-03", "amount": 1200,
        "category_id": 1, "category_name": "食費", "memo": "昼",
    }
    trend = schemas.Trend(
        range="6", category_ids=(1, 3),
        points=(schemas.TrendPoint(YearMonth(2026, 11), 0), schemas.TrendPoint(YearMonth(2026, 12), 500)),
        total_budget=1000, budget_line=None,
    )
    d = trend.to_dict()
    assert d["points"] == [{"month": "2026-11", "total": 0}, {"month": "2026-12", "total": 500}]
    assert d["category_ids"] == [1, 3]
    json.dumps(d)  # そのまま JSON にできる


def test_to_dict_budget_status_level_is_string():
    status = schemas.BudgetStatus.from_status(budget.evaluate(900, 1000))
    d = status.to_dict()
    assert d["level"] == "warning" and d["percent"] == 90 and d["remaining"] == 100
    json.dumps(d)


def test_year_month_to_dict():
    assert YearMonth(2026, 1).to_dict() == {"year": 2026, "month": 1}


def test_schemas_are_frozen():
    c = schemas.CategoryOut(1, "食費")
    with pytest.raises(AttributeError):
        c.name = "x"


def test_expense_filter_defaults():
    f = schemas.ExpenseFilter()
    assert (f.start, f.end, f.category_ids, f.keyword) == (None, None, (), "")


# ---- db_session ----


def test_session_opens_and_closes(tmp_path):
    path = tmp_path / "s.db"
    with db_session.session(path) as conn:
        conn.execute("SELECT 1")
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")  # 閉じている


def test_session_closes_on_error(tmp_path):
    with pytest.raises(RuntimeError):
        with db_session.session(tmp_path / "s.db") as conn:
            raise RuntimeError
    with pytest.raises(sqlite3.ProgrammingError):
        conn.execute("SELECT 1")


def test_session_uses_config_path(tmp_path, monkeypatch):
    path = tmp_path / "env.db"
    monkeypatch.setenv("KAKEIBO_DB", str(path))
    db_session.initialize()
    with db_session.session() as conn:
        assert len(db.list_categories(conn)) == 10
    assert path.exists()


def test_session_has_foreign_keys_and_rows(tmp_path):
    with db_session.session(tmp_path / "s.db") as conn:
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.row_factory is sqlite3.Row


def test_session_is_not_shared_across_threads(tmp_path):
    """接続はスレッドをまたいで使い回さない(別スレッドから使うとエラー)。"""
    caught = []
    with db_session.session(tmp_path / "s.db") as conn:
        def use():
            try:
                conn.execute("SELECT 1")
            except sqlite3.ProgrammingError as e:
                caught.append(e)
        t = threading.Thread(target=use)
        t.start()
        t.join()
    assert caught


def test_each_session_is_a_new_connection(tmp_path):
    with db_session.session(tmp_path / "s.db") as a, db_session.session(tmp_path / "s.db") as b:
        assert a is not b
