"""app.py の画面テスト(streamlit.testing.AppTest を使用)。"""
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from kakeibo import db, period

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")
THIS_MONTH = period.shift_month(date.today(), 0)
LAST_MONTH = period.shift_month(THIS_MONTH, -1)
SUBMIT_ADD = "FormSubmitter:add_form-登録"


def month_label(month):
    return f"{month.year}年{month.month}月"


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setenv("KAKEIBO_DB_PATH", str(path))
    return path


@pytest.fixture
def seed(db_path):
    """当月・前月にデータを入れる。カテゴリ id: 1=食費, 3=交通費, 7=娯楽。"""
    conn = db.connect(db_path)
    db.init_db(conn)
    db.add_expense(conn, THIS_MONTH, 1000, 1, "ランチ")
    db.add_expense(conn, THIS_MONTH.replace(day=2), 500, 3, "電車")
    db.add_expense(conn, THIS_MONTH.replace(day=3), 3000, 7, "映画 Lunch")
    db.add_expense(conn, LAST_MONTH, 2000, 1, "先月のランチ")
    conn.close()


def run_app():
    at = AppTest.from_file(APP_PATH, default_timeout=10)
    at.run()
    assert not at.exception
    return at


def stored(db_path):
    conn = db.connect(db_path)
    try:
        return db.list_expenses(conn)
    finally:
        conn.close()


def table(at):
    return at.dataframe[0].value


def metric(at, label):
    return next(m for m in at.metric if m.label == label)


def markdown_text(at):
    return " ".join(m.value for m in at.markdown)


# ---- 起動・月ナビ・サマリー ----

def test_startup_initializes_db_and_shows_current_month(db_path):
    at = run_app()
    assert db_path.exists()
    assert month_label(THIS_MONTH) in markdown_text(at)
    assert metric(at, "支出合計").value == "¥0"
    assert metric(at, "件数").value == "0件"


def test_summary_metrics(seed):
    at = run_app()
    assert metric(at, "支出合計").value == "¥4,500"
    assert metric(at, "件数").value == "3件"
    # 前月 2,000円 → 当月 4,500円 で +125%
    assert metric(at, "前月比").value == "+125.0%"
    assert "+2,500" in metric(at, "前月比").delta


def test_month_navigation(seed):
    at = run_app()
    at.button(key="prev_month").click().run()
    assert not at.exception
    assert month_label(LAST_MONTH) in markdown_text(at)
    assert metric(at, "支出合計").value == "¥2,000"
    # 明細の期間も前月に連動する
    assert list(table(at)["メモ"]) == ["先月のランチ"]

    at.button(key="next_month").click().run()
    at.button(key="next_month").click().run()
    assert month_label(period.shift_month(THIS_MONTH, 1)) in markdown_text(at)
    assert metric(at, "支出合計").value == "¥0"

    at.button(key="this_month").click().run()
    assert month_label(THIS_MONTH) in markdown_text(at)


def test_no_previous_month_shows_dash(db_path):
    conn = db.connect(db_path)
    db.init_db(conn)
    db.add_expense(conn, THIS_MONTH, 1000, 1)
    conn.close()
    at = run_app()
    assert metric(at, "前月比").value == "—"


# ---- 明細の表 ----

def test_table_shows_current_month(seed):
    at = run_app()
    df = table(at)
    assert sorted(df["メモ"]) == ["ランチ", "映画 Lunch", "電車"]
    assert list(df["カテゴリ"].iloc[0]) in (["食費"], ["交通費"], ["娯楽"])
    assert df["金額"].dtype.kind == "i"  # 表示は列設定で ¥ 形式、値は整数のまま


# ---- 検索 ----

def test_search_keyword(seed):
    at = run_app()
    at.text_input(key="keyword").set_value("lunch").run()
    assert list(table(at)["メモ"]) == ["映画 Lunch"]


def test_search_categories(seed):
    at = run_app()
    at.multiselect(key="filter_categories").set_value([1, 3]).run()
    assert sorted(table(at)["メモ"]) == ["ランチ", "電車"]


def test_search_period(seed):
    at = run_app()
    at.date_input(key="period").set_value((LAST_MONTH, period.month_bounds(THIS_MONTH)[1])).run()
    assert len(table(at)) == 4


def test_search_no_match(seed):
    at = run_app()
    at.text_input(key="keyword").set_value("該当なし").run()
    assert not at.exception
    assert len(table(at)) == 0


# ---- 登録ダイアログ ----

def open_add(at):
    at.button(key="open_add").click().run()
    assert not at.exception
    return at


def test_register_via_dialog(db_path):
    at = open_add(run_app())
    assert at.date_input(key="expense_date").value == date.today()
    at.number_input(key="amount").set_value(1500)
    at.selectbox(key="category").set_value(3)
    at.text_input(key="memo").set_value("バス")
    at.button(key=SUBMIT_ADD).click().run()

    assert not at.exception
    rows = stored(db_path)
    assert [(r["amount"], r["category_name"], r["memo"]) for r in rows] == [(1500, "交通費", "バス")]
    assert any("登録しました" in t.value for t in at.toast)
    if date.today().month == THIS_MONTH.month:
        assert "バス" in list(table(at)["メモ"])


@pytest.mark.parametrize("amount", [0, None])
def test_register_invalid_amount_shows_error(db_path, amount):
    at = open_add(run_app())
    at.number_input(key="amount").set_value(amount)
    at.button(key=SUBMIT_ADD).click().run()

    assert not at.exception
    assert len(at.error) == 1
    assert "金額" in at.error[0].value
    assert stored(db_path) == []


# ---- 削除ダイアログ ----

def test_delete_requires_confirmation(seed, db_path):
    target = next(r["id"] for r in stored(db_path) if r["memo"] == "電車")

    at = run_app()
    at.button(key="open_delete").click().run()
    at.multiselect(key="delete_ids").set_value([target])
    at.button(key="cancel_delete").click().run()
    assert len(stored(db_path)) == 4  # キャンセルでは消えない

    at.button(key="open_delete").click().run()
    assert any("元に戻せません" in w.value for w in at.warning)
    at.multiselect(key="delete_ids").set_value([target])
    at.button(key="confirm_delete").click().run()

    assert not at.exception
    assert "電車" not in [r["memo"] for r in stored(db_path)]
    assert len(stored(db_path)) == 3
    assert any("削除しました" in t.value for t in at.toast)


def test_delete_without_selection_shows_error(seed, db_path):
    at = run_app()
    at.button(key="open_delete").click().run()
    at.button(key="confirm_delete").click().run()
    assert not at.exception
    assert any("選んでください" in e.value for e in at.error)
    assert len(stored(db_path)) == 4


# ---- 選択状態(支出 ID で管理) ----
# 表の行選択は st.session_state.selected_ids(支出 ID の set)が唯一の正。
# ブラウザ操作の代わりに、ここへ ID を入れてから実行して挙動を確かめる。

def ids_by_memo(db_path):
    return {r["memo"]: r["id"] for r in stored(db_path)}


def run_with_selection(ids):
    at = AppTest.from_file(APP_PATH, default_timeout=10)
    at.session_state["selected_ids"] = set(ids)
    at.run()
    assert not at.exception
    return at


def delete_via_dialog(at, ids):
    at.button(key="open_delete").click().run()
    at.multiselect(key="delete_ids").set_value(list(ids))
    at.button(key="confirm_delete").click().run()
    assert not at.exception


def test_selection_is_reflected_in_table_and_delete_dialog(seed, db_path):
    ids = ids_by_memo(db_path)
    at = run_with_selection([ids["電車"]])
    assert at.session_state["selected_ids"] == {ids["電車"]}
    assert at.button(key="open_delete").label == "選択した1件を削除"
    at.button(key="open_delete").click().run()
    assert at.multiselect(key="delete_ids").value == [ids["電車"]]


def test_deleting_selected_row_does_not_select_next_row(seed, db_path):
    """不具合の再現: 削除した行の次の行が選択状態にならないこと。"""
    ids = ids_by_memo(db_path)
    at = run_with_selection([ids["電車"]])
    delete_via_dialog(at, [ids["電車"]])

    assert at.session_state["selected_ids"] == set()
    assert at.button(key="open_delete").label == "削除…"
    at.run()  # 次の操作(再描画)をしても選択は復活しない
    assert at.session_state["selected_ids"] == set()


def test_deleting_other_row_keeps_selection_on_same_expense(seed, db_path):
    ids = ids_by_memo(db_path)
    # 表は日付の新しい順: 映画 Lunch, 電車, ランチ。先頭を消すと位置が1つずつずれる
    at = run_with_selection([ids["電車"], ids["ランチ"]])
    delete_via_dialog(at, [ids["映画 Lunch"]])

    assert at.session_state["selected_ids"] == {ids["電車"], ids["ランチ"]}
    assert list(table(at)["メモ"]) == ["電車", "ランチ"]


def test_register_keeps_selection_on_same_expense(seed, db_path):
    ids = ids_by_memo(db_path)
    at = run_with_selection([ids["ランチ"]])
    at.button(key="open_add").click().run()
    at.date_input(key="expense_date").set_value(THIS_MONTH)  # 表の位置がずれる日付で登録
    at.number_input(key="amount").set_value(700)
    at.text_input(key="memo").set_value("追加")
    at.button(key=SUBMIT_ADD).click().run()

    assert not at.exception
    assert at.session_state["selected_ids"] == {ids["ランチ"]}


def test_filter_drops_hidden_rows_from_selection(seed, db_path):
    ids = ids_by_memo(db_path)
    at = run_with_selection([ids["電車"], ids["映画 Lunch"]])
    at.text_input(key="keyword").set_value("lunch").run()

    # 表示されていない「電車」は選択から外れ、削除ダイアログの初期値にも入らない
    assert at.session_state["selected_ids"] == {ids["映画 Lunch"]}
    at.button(key="open_delete").click().run()
    assert at.multiselect(key="delete_ids").value == [ids["映画 Lunch"]]

    # 絞り込みを解除しても、外れた行が勝手に選択状態に戻ることはない
    at.text_input(key="keyword").set_value("").run()
    assert at.session_state["selected_ids"] == {ids["映画 Lunch"]}


def test_month_change_clears_selection_of_hidden_rows(seed, db_path):
    ids = ids_by_memo(db_path)
    at = run_with_selection([ids["電車"]])
    at.button(key="prev_month").click().run()
    assert at.session_state["selected_ids"] == set()

    # 前月で削除ボタンを押しても、当月の「電車」は対象にならない
    at.button(key="open_delete").click().run()
    assert at.multiselect(key="delete_ids").value == []
    at.button(key="confirm_delete").click().run()
    assert len(stored(db_path)) == 4
