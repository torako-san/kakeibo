"""app.py の画面テスト(streamlit.testing.AppTest を使用)。"""
import re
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
    at.text_input(key="amount").set_value("1500")
    at.selectbox(key="category").set_value(3)
    at.text_input(key="memo").set_value("バス")
    at.button(key=SUBMIT_ADD).click().run()

    assert not at.exception
    rows = stored(db_path)
    assert [(r["amount"], r["category_name"], r["memo"]) for r in rows] == [(1500, "交通費", "バス")]
    assert any("登録しました" in t.value for t in at.toast)
    if date.today().month == THIS_MONTH.month:
        assert "バス" in list(table(at)["メモ"])


@pytest.mark.parametrize("amount", ["0", ""])
def test_register_invalid_amount_shows_error(db_path, amount):
    at = open_add(run_app())
    at.text_input(key="amount").set_value(amount)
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
    assert at.button(key="open_delete").label == "削除(1件)"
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


def test_deleting_other_row_clears_selection(seed, db_path):
    # 仕様変更(段階6の修正): 削除後は、削除しなかった行も含めてすべて未選択に戻す。
    # 以前は「選択は同じ支出に付いたまま」を確認していた
    ids = ids_by_memo(db_path)
    # 表は日付の新しい順: 映画 Lunch, 電車, ランチ。先頭を消すと位置が1つずつずれる
    at = run_with_selection([ids["電車"], ids["ランチ"]])
    delete_via_dialog(at, [ids["映画 Lunch"]])

    assert at.session_state["selected_ids"] == set()
    assert list(table(at)["メモ"]) == ["電車", "ランチ"]


def test_register_keeps_selection_on_same_expense(seed, db_path):
    ids = ids_by_memo(db_path)
    at = run_with_selection([ids["ランチ"]])
    at.button(key="open_add").click().run()
    at.date_input(key="expense_date").set_value(THIS_MONTH)  # 表の位置がずれる日付で登録
    at.text_input(key="amount").set_value("700")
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


# ---- 編集 ----

def edit_keys(expense_id):
    return {
        "date": f"edit_date_{expense_id}",
        "amount": f"edit_amount_{expense_id}",
        "category": f"edit_category_{expense_id}",
        "memo": f"edit_memo_{expense_id}",
        "submit": f"FormSubmitter:edit_form_{expense_id}-保存",
    }


def open_edit(at):
    at.button(key="open_edit").click().run()
    assert not at.exception
    return at


def stored_by_id(db_path, expense_id):
    return next((r for r in stored(db_path) if r["id"] == expense_id), None)


@pytest.mark.parametrize("memos, enabled", [([], False), (["電車"], True), (["電車", "ランチ"], False)])
def test_edit_button_enabled_only_for_single_selection(seed, db_path, memos, enabled):
    ids = ids_by_memo(db_path)
    at = run_with_selection([ids[m] for m in memos])
    assert at.button(key="open_edit").disabled is (not enabled)


def test_edit_dialog_has_current_values(seed, db_path):
    target = ids_by_memo(db_path)["電車"]
    k = edit_keys(target)
    at = open_edit(run_with_selection([target]))
    assert at.date_input(key=k["date"]).value == THIS_MONTH.replace(day=2)
    assert at.text_input(key=k["amount"]).value == "500"
    assert at.selectbox(key=k["category"]).value == 3
    assert at.text_input(key=k["memo"]).value == "電車"


def test_edit_saves_and_closes(seed, db_path):
    target = ids_by_memo(db_path)["電車"]
    k = edit_keys(target)
    at = open_edit(run_with_selection([target]))
    at.text_input(key=k["amount"]).set_value("650")
    at.selectbox(key=k["category"]).set_value(1)
    at.text_input(key=k["memo"]).set_value("バス")
    at.button(key=k["submit"]).click().run()

    assert not at.exception
    row = stored_by_id(db_path, target)
    assert (row["amount"], row["category_name"], row["memo"]) == (650, "食費", "バス")
    assert any("更新しました" in t.value for t in at.toast)
    assert "バス" in list(table(at)["メモ"])
    # ダイアログは閉じている
    assert k["amount"] not in [w.key for w in at.text_input]
    # 表示されたままなので選択も同じ支出に残る
    assert at.session_state["selected_ids"] == {target}


def test_edit_non_positive_amount_shows_error_and_keeps_dialog(seed, db_path):
    target = ids_by_memo(db_path)["電車"]
    k = edit_keys(target)
    at = open_edit(run_with_selection([target]))
    at.text_input(key=k["amount"]).set_value("0")
    at.button(key=k["submit"]).click().run()

    assert not at.exception
    assert any("金額" in e.value for e in at.error)
    assert stored_by_id(db_path, target)["amount"] == 500
    # ダイアログは開いたまま
    assert k["amount"] in [w.key for w in at.text_input]


def test_edit_unknown_category_shows_error_and_keeps_dialog(seed, db_path):
    """ダイアログを開いたあとでカテゴリが消えた場合。"""
    target = ids_by_memo(db_path)["電車"]
    k = edit_keys(target)
    at = open_edit(run_with_selection([target]))
    at.selectbox(key=k["category"]).set_value(9)  # 医療(未使用)
    conn = db.connect(db_path)
    with conn:
        conn.execute("DELETE FROM categories WHERE id = ?", (9,))
    conn.close()
    at.button(key=k["submit"]).click().run()

    assert not at.exception
    assert any("カテゴリ" in e.value for e in at.error)
    assert stored_by_id(db_path, target)["category_id"] == 3
    assert k["amount"] in [w.key for w in at.text_input]


def test_edit_already_deleted_shows_error_and_closes(seed, db_path):
    target = ids_by_memo(db_path)["電車"]
    k = edit_keys(target)
    at = open_edit(run_with_selection([target]))
    conn = db.connect(db_path)
    db.delete_expense(conn, target)  # 別の操作で先に削除された
    conn.close()
    at.text_input(key=k["memo"]).set_value("変更")
    at.button(key=k["submit"]).click().run()

    assert not at.exception
    assert any("既に削除" in e.value for e in at.error)
    assert k["amount"] not in [w.key for w in at.text_input]  # 閉じている
    assert at.session_state["selected_ids"] == set()
    assert "変更" not in [r["memo"] for r in stored(db_path)]


def test_edit_moving_out_of_view_drops_selection(seed, db_path):
    target = ids_by_memo(db_path)["電車"]
    k = edit_keys(target)
    at = open_edit(run_with_selection([target]))
    at.date_input(key=k["date"]).set_value(LAST_MONTH)  # 表示中の期間(当月)の外へ
    at.button(key=k["submit"]).click().run()

    assert not at.exception
    assert stored_by_id(db_path, target)["date"] == LAST_MONTH.isoformat()
    assert "電車" not in list(table(at)["メモ"])
    assert at.session_state["selected_ids"] == set()
    assert at.button(key="open_edit").disabled


# ---- 金額の入力(全角・記号の正規化) ----
# 不具合: 金額欄が数値入力(<input type="number">)で、ブラウザが数値と認めない入力は
# 値が空として扱われ、編集では元の金額のまま保存されていた。
# 入力された文字列をそのまま受け取り、kakeibo.money.parse_amount で正規化する。

def dialog_open(at, key):
    return key in [w.key for w in at.text_input]


@pytest.mark.parametrize("raw", ["１２３４", "¥1,234円", "１，２３４円", "  1、234 "])
def test_register_normalizes_amount(db_path, raw):
    at = open_add(run_app())
    at.text_input(key="amount").set_value(raw)
    at.button(key=SUBMIT_ADD).click().run()

    assert not at.exception
    assert [r["amount"] for r in stored(db_path)] == [1234]
    toast = " ".join(t.value for t in at.toast)
    assert "¥1,234" in toast
    assert f"「{raw.strip()}」→ ¥1,234" in toast  # 正規化後の値を確認表示


def test_register_plain_amount_has_no_conversion_note(db_path):
    at = open_add(run_app())
    at.text_input(key="amount").set_value("1234")
    at.button(key=SUBMIT_ADD).click().run()
    assert "→" not in " ".join(t.value for t in at.toast)


@pytest.mark.parametrize(
    "raw, reason",
    [("", "入力"), ("abc", "数字"), ("1.5", "小数"), ("0", "1円以上"),
     ("ー100", "マイナス"), ("−100", "マイナス")],
)
def test_register_invalid_amount_text_shows_reason(db_path, raw, reason):
    at = open_add(run_app())
    at.text_input(key="amount").set_value(raw)
    at.button(key=SUBMIT_ADD).click().run()

    assert not at.exception
    assert len(at.error) == 1 and reason in at.error[0].value
    assert stored(db_path) == []
    assert dialog_open(at, "amount")


@pytest.mark.parametrize("raw", ["１２３４", "¥1,234円"])
def test_edit_saves_normalized_amount_not_original(seed, db_path, raw):
    """不具合の再現: 元の金額(500)ではなく、入力した金額で保存されること。"""
    target = ids_by_memo(db_path)["電車"]
    k = edit_keys(target)
    at = open_edit(run_with_selection([target]))
    at.text_input(key=k["amount"]).set_value(raw)
    at.button(key=k["submit"]).click().run()

    assert not at.exception
    assert stored_by_id(db_path, target)["amount"] == 1234
    toast = " ".join(t.value for t in at.toast)
    assert "¥1,234 に更新しました" in toast
    assert f"「{raw}」→ ¥1,234" in toast


@pytest.mark.parametrize(
    "raw, reason",
    [("", "入力"), ("五百", "数字"), ("500.5", "小数"), ("０", "1円以上"),
     ("－５００", "マイナス"), ("ー500", "マイナス")],
)
def test_edit_invalid_amount_text_keeps_original_and_dialog(seed, db_path, raw, reason):
    target = ids_by_memo(db_path)["電車"]
    k = edit_keys(target)
    at = open_edit(run_with_selection([target]))
    at.text_input(key=k["amount"]).set_value(raw)
    at.button(key=k["submit"]).click().run()

    assert not at.exception
    assert len(at.error) == 1 and reason in at.error[0].value
    assert stored_by_id(db_path, target)["amount"] == 500  # 保存されていない
    assert not at.toast  # 「更新しました」は出ない
    assert dialog_open(at, k["amount"])


# ---- 予算 ----
# カテゴリ id: 1=食費, 2=日用品, 3=交通費, 7=娯楽, 9=医療
SUBMIT_BUDGET = "FormSubmitter:budget_form-保存"


def set_budgets(db_path, by_category=None, total=None):
    conn = db.connect(db_path)
    db.init_db(conn)
    for category_id, amount in (by_category or {}).items():
        db.set_category_budget(conn, category_id, amount)
    if total is not None:
        db.set_total_budget(conn, total)
    conn.close()


def budget_rows(at):
    """表示中の予算行を {カテゴリ名: HTML} で返す。全体予算は "__total__"。"""
    rows = {}
    for m in at.markdown:
        found = re.search(r'class="budget-row[^"]*" data-name="([^"]+)"', m.value)
        if found:
            rows[found.group(1)] = m.value
    return rows


def stored_budgets(db_path):
    conn = db.connect(db_path)
    try:
        return (
            {b["category_name"]: b["amount"] for b in db.list_category_budgets(conn)},
            db.get_total_budget(conn),
        )
    finally:
        conn.close()


def test_budget_display_levels(seed, db_path):
    # 当月の使用額: 食費 1,000 / 交通費 500 / 娯楽 3,000 / 日用品 0
    set_budgets(db_path, {1: 1000, 3: 600, 7: 2000, 2: 5000})
    at = run_app()
    rows = budget_rows(at)

    assert set(rows) == {"食費", "日用品", "交通費", "娯楽"}  # 予算なしのカテゴリは出ない
    assert "¥1,000 / ¥1,000" in rows["食費"] and "level-warning" in rows["食費"]  # ちょうど100%
    assert "残り ¥0" in rows["食費"]
    assert "¥500 / ¥600" in rows["交通費"] and "level-warning" in rows["交通費"]  # 83%
    assert "¥3,000 / ¥2,000" in rows["娯楽"] and "level-over" in rows["娯楽"]
    assert "¥1,000 超過" in rows["娯楽"]
    assert "¥0 / ¥5,000" in rows["日用品"] and "level-ok" in rows["日用品"]
    assert "残り ¥5,000" in rows["日用品"]
    assert "__total__" not in rows  # 全体予算は未設定


def test_budget_display_follows_month_navigation(seed, db_path):
    set_budgets(db_path, {1: 1000})
    at = run_app()
    at.button(key="prev_month").click().run()
    row = budget_rows(at)["食費"]
    assert "¥2,000 / ¥1,000" in row and "level-over" in row


def test_total_budget_progress(seed, db_path):
    set_budgets(db_path, total=4000)  # 当月合計 4,500
    rows = budget_rows(run_app())
    assert "¥4,500 / ¥4,000" in rows["__total__"]
    assert "level-over" in rows["__total__"] and "¥500 超過" in rows["__total__"]


def test_no_budget_shows_hint(seed, db_path):
    at = run_app()
    assert budget_rows(at) == {}
    assert any("予算は未設定" in c.value for c in at.caption)


def open_budget(at):
    at.button(key="open_budget").click().run()
    assert not at.exception
    return at


def test_budget_dialog_has_current_values(seed, db_path):
    set_budgets(db_path, {1: 30000}, total=100000)
    at = open_budget(run_app())
    assert at.text_input(key="budget_total").value == "100000"
    assert at.text_input(key="budget_cat_1").value == "30000"
    assert at.text_input(key="budget_cat_3").value == ""


def test_budget_dialog_set_update_delete(seed, db_path):
    set_budgets(db_path, {1: 30000, 7: 10000})
    at = open_budget(run_app())
    at.text_input(key="budget_total").set_value("１０，０００")   # 新規(全角)
    at.text_input(key="budget_cat_1").set_value("¥25,000円")       # 変更
    at.text_input(key="budget_cat_7").set_value("")                # 削除
    at.text_input(key="budget_cat_3").set_value("600")             # 新規
    at.button(key=SUBMIT_BUDGET).click().run()

    assert not at.exception
    assert stored_budgets(db_path) == ({"食費": 25000, "交通費": 600}, 10000)
    assert any("予算を保存しました" in t.value for t in at.toast)
    assert "budget_total" not in [w.key for w in at.text_input]  # 閉じている
    assert set(budget_rows(at)) == {"食費", "交通費", "__total__"}


def test_budget_dialog_clear_total(seed, db_path):
    set_budgets(db_path, total=50000)
    at = open_budget(run_app())
    at.text_input(key="budget_total").set_value("  ")
    at.button(key=SUBMIT_BUDGET).click().run()
    assert stored_budgets(db_path) == ({}, None)


@pytest.mark.parametrize("raw, reason", [("0", "1円以上"), ("abc", "数字"), ("ー100", "マイナス"), ("1.5", "小数")])
def test_budget_dialog_invalid_input_saves_nothing(seed, db_path, raw, reason):
    set_budgets(db_path, {1: 30000})
    at = open_budget(run_app())
    at.text_input(key="budget_cat_3").set_value("600")   # 正しい入力があっても
    at.text_input(key="budget_cat_7").set_value(raw)     # 1つでも不正なら何も保存しない
    at.button(key=SUBMIT_BUDGET).click().run()

    assert not at.exception
    assert len(at.error) == 1
    assert "娯楽" in at.error[0].value and reason in at.error[0].value
    assert stored_budgets(db_path) == ({"食費": 30000}, None)
    assert "budget_total" in [w.key for w in at.text_input]  # 開いたまま


def test_budget_dialog_db_failure_rolls_back_everything(seed, db_path):
    """保存の途中で DB エラーが起きても、何も反映されずエラーが表示される。"""
    set_budgets(db_path, {1: 30000}, total=100000)
    conn = db.connect(db_path)
    conn.execute(  # 娯楽(id=7)の書き込みだけ失敗させる
        "CREATE TRIGGER fail_fun BEFORE INSERT ON category_budgets "
        "WHEN NEW.category_id = 7 BEGIN SELECT RAISE(ABORT, 'テスト用の失敗'); END"
    )
    conn.commit()
    conn.close()

    at = open_budget(run_app())
    at.text_input(key="budget_total").set_value("50000")
    at.text_input(key="budget_cat_1").set_value("")
    at.text_input(key="budget_cat_3").set_value("600")
    at.text_input(key="budget_cat_7").set_value("2000")
    at.button(key=SUBMIT_BUDGET).click().run()

    assert not at.exception
    assert len(at.error) == 1 and "保存できませんでした" in at.error[0].value
    assert stored_budgets(db_path) == ({"食費": 30000}, 100000)
    assert "budget_total" in [w.key for w in at.text_input]  # 開いたまま


# ---- CSV 入出力 ----
# カテゴリ id: 1=食費, 3=交通費, 7=娯楽。seed: 当月 ランチ/電車/映画 Lunch、前月 先月のランチ

def download_bytes(at, key):
    """ダウンロードボタンが配信するファイルの中身を取り出す(AppTest のメモリ上のメディア保存先から)。"""
    import gc

    from streamlit.runtime.memory_media_file_storage import MemoryMediaFileStorage

    button = at.download_button(key=key)
    file_id = button.proto.url.rsplit("/", 1)[-1].split(".")[0]
    for obj in gc.get_objects():
        if isinstance(obj, MemoryMediaFileStorage):
            try:
                return obj.get_file(file_id).content
            except Exception:
                continue
    raise AssertionError("ダウンロードファイルが見つからない")


def csv_rows(data: bytes) -> list[list[str]]:
    import csv
    import io

    assert data.startswith(b"\xef\xbb\xbf")
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))


def test_export_filtered_and_all(seed, db_path):
    at = run_app()
    at.text_input(key="keyword").set_value("lunch").run()  # 表示中: 映画 Lunch の1件

    assert at.radio(key="export_scope").value == "filtered"
    rows = csv_rows(download_bytes(at, "export_csv"))
    assert rows[0] == ["日付", "金額", "カテゴリ", "メモ"]
    assert [r[3] for r in rows[1:]] == ["映画 Lunch"]

    at.radio(key="export_scope").set_value("all").run()
    rows = csv_rows(download_bytes(at, "export_csv"))
    # 全件は絞り込み・月に関係なく、日付の古い順
    assert [r[3] for r in rows[1:]] == ["先月のランチ", "ランチ", "電車", "映画 Lunch"]
    assert rows[1][0] == LAST_MONTH.isoformat() and rows[1][1] == "2000"


def test_export_escapes_formula(db_path):
    conn = db.connect(db_path)
    db.init_db(conn)
    db.add_expense(conn, THIS_MONTH, 100, 1, "=HYPERLINK(\"http://x\")")
    conn.close()
    rows = csv_rows(download_bytes(run_app(), "export_csv"))
    assert rows[1][3] == "'=HYPERLINK(\"http://x\")"


def open_import(at):
    at.button(key="open_import").click().run()
    assert not at.exception
    return at


def upload(at, text: str, encoding="utf-8-sig", name="import.csv"):
    at.file_uploader(key="import_file").set_value((name, text.encode(encoding), "text/csv")).run()
    assert not at.exception
    return at


def import_metric(at, label):
    return next(m for m in at.metric if m.label == label).value


VALID_CSV = (
    "日付,金額,カテゴリ,メモ\n"
    "2026/11/03,\"¥1,200\",食費,取り込み1\n"
    "2026-11-04,３００,交通費,取り込み2\n"
)


def test_import_preview_and_commit(seed, db_path):
    at = upload(open_import(run_app()), VALID_CSV)
    assert import_metric(at, "取り込み予定") == "2件"
    assert import_metric(at, "重複") == "0件"
    assert import_metric(at, "エラー") == "0件"
    assert len(stored(db_path)) == 4  # プレビューの段階では保存しない

    assert not at.button(key="confirm_import").disabled
    at.button(key="confirm_import").click().run()
    assert not at.exception
    added = {r["memo"]: r for r in stored(db_path) if r["memo"].startswith("取り込み")}
    assert (added["取り込み1"]["date"], added["取り込み1"]["amount"]) == ("2026-11-03", 1200)
    assert added["取り込み2"]["category_name"] == "交通費"
    assert any("2件を取り込みました" in t.value for t in at.toast)


def test_import_shift_jis(seed, db_path):
    # Shift_JIS には半角の「¥」(U+00A5)がないため、全角の「￥」にしたデータで確認する
    at = upload(open_import(run_app()), VALID_CSV.replace("¥", "\uffe5"), encoding="cp932")
    assert import_metric(at, "取り込み予定") == "2件"
    assert any("Shift_JIS" in c.value for c in at.caption)


def test_import_with_error_rows_is_blocked(seed, db_path):
    text = VALID_CSV + "2026/02/30,100,食費,\n2026-11-05,0,外食,\n"
    at = upload(open_import(run_app()), text)
    assert import_metric(at, "エラー") == "2件"
    assert at.button(key="confirm_import").disabled
    errors = next(d.value for d in at.dataframe if "行" in d.value.columns)
    assert list(errors["行"]) == [4, 5]
    assert "日付" in errors["内容"].iloc[0]
    assert "金額" in errors["内容"].iloc[1] and "外食" in errors["内容"].iloc[1]
    assert len(stored(db_path)) == 4


def test_import_skips_duplicates_by_default(seed, db_path):
    # 「ランチ」(当月1日・1000円・食費)は既存と同じ
    text = f"日付,金額,カテゴリ,メモ\n{THIS_MONTH.isoformat()},1000,食費,ランチ\n2026-11-05,500,食費,新規\n"
    at = upload(open_import(run_app()), text)
    assert import_metric(at, "取り込み予定") == "1件"
    assert import_metric(at, "重複") == "1件"
    assert at.checkbox(key="import_include_dups").value is False
    at.button(key="confirm_import").click().run()
    assert [r["memo"] for r in stored(db_path)].count("ランチ") == 1
    assert "新規" in [r["memo"] for r in stored(db_path)]
    assert any("1件を取り込みました" in t.value and "重複" in t.value for t in at.toast)


def test_import_can_include_duplicates(seed, db_path):
    text = f"日付,金額,カテゴリ,メモ\n{THIS_MONTH.isoformat()},1000,食費,ランチ\n"
    at = upload(open_import(run_app()), text)
    at.checkbox(key="import_include_dups").check().run()
    assert import_metric(at, "取り込み予定") == "1件"
    at.button(key="confirm_import").click().run()
    assert [r["memo"] for r in stored(db_path)].count("ランチ") == 2


def test_import_too_large_file(seed, db_path):
    from kakeibo import csv_io

    text = "日付,金額,カテゴリ,メモ\n" + "#" * csv_io.MAX_BYTES
    at = upload(open_import(run_app()), text, encoding="utf-8")
    assert any("5MB" in e.value for e in at.error)
    assert not [b for b in at.button if b.key == "confirm_import"]


def test_import_missing_column(seed, db_path):
    at = upload(open_import(run_app()), "日付,金額,メモ\n2026-11-01,100,x\n")
    assert any("カテゴリ" in e.value for e in at.error)
    assert not [b for b in at.button if b.key == "confirm_import"]


def test_import_db_failure_rolls_back(seed, db_path):
    conn = db.connect(db_path)
    conn.execute(
        "CREATE TRIGGER fail_import BEFORE INSERT ON expenses WHEN NEW.memo = '取り込み2' "
        "BEGIN SELECT RAISE(ABORT, 'テスト用の失敗'); END"
    )
    conn.commit()
    conn.close()

    at = upload(open_import(run_app()), VALID_CSV)
    at.button(key="confirm_import").click().run()
    assert not at.exception
    assert any("取り込めませんでした" in e.value for e in at.error)
    assert len(stored(db_path)) == 4  # 1件目も入っていない


# ---- 削除・一括操作のあとの選択リセット ----
# st.dataframe のブラウザ側のチェック操作は AppTest では再現できない(行を選択する API がない)。
# そのため、サーバー側の selected_ids、表のウィジェット id(key を含む)、
# ブラウザに復元させる選択(selection_default)を確認する。

def table_widget_id(at):
    return at.dataframe[0].proto.id


def table_default_rows(at):
    import json

    return json.loads(at.dataframe[0].proto.selection_default)["selection"]["rows"]


def test_delete_clears_selection_of_rows_not_deleted(seed, db_path):
    """3行選択 → ダイアログで1行だけ削除 → 残りの2行も未選択に戻る。"""
    ids = ids_by_memo(db_path)
    at = run_with_selection([ids["映画 Lunch"], ids["電車"], ids["ランチ"]])
    assert sorted(table_default_rows(at)) == [0, 1, 2]
    delete_via_dialog(at, [ids["映画 Lunch"]])

    assert at.session_state["selected_ids"] == set()
    assert table_default_rows(at) == []
    assert at.button(key="open_delete").label == "削除…"
    assert at.button(key="open_edit").disabled


def test_delete_all_rows_clears_selection(seed, db_path):
    ids = ids_by_memo(db_path)
    targets = [ids["映画 Lunch"], ids["電車"], ids["ランチ"]]
    at = run_with_selection(targets)
    delete_via_dialog(at, targets)
    assert at.session_state["selected_ids"] == set()
    assert len(table(at)) == 0


def test_import_resets_selection_and_table_widget(seed, db_path):
    """表示中の行が変わらない一括操作でも、選択と表の状態をリセットする。"""
    ids = ids_by_memo(db_path)
    at = run_with_selection([ids["電車"]])
    before = table_widget_id(at)
    # 当月の表示に出ない日付(前々月)の行を取り込む → 表示中の行は変わらない
    old = period.shift_month(THIS_MONTH, -2).isoformat()
    upload(open_import(at), f"日付,金額,カテゴリ,メモ\n{old},100,食費,古い支出\n")
    at.button(key="confirm_import").click().run()
    assert not at.exception

    assert list(table(at)["メモ"]) == ["映画 Lunch", "電車", "ランチ"]
    assert at.session_state["selected_ids"] == set()
    assert table_widget_id(at) != before
    assert table_default_rows(at) == []


def test_delete_cancel_keeps_selection(seed, db_path):
    """キャンセルは削除ではないので、選択はそのまま。"""
    ids = ids_by_memo(db_path)
    at = run_with_selection([ids["電車"], ids["ランチ"]])
    before = table_widget_id(at)
    at.button(key="open_delete").click().run()
    at.button(key="cancel_delete").click().run()
    assert at.session_state["selected_ids"] == {ids["電車"], ids["ランチ"]}
    assert table_widget_id(at) == before


# ---- 複数削除の再発防止 ----
# 当月に5件。表は日付の新しい順なので、位置 0〜4 = E, D, C, B, A。
# カテゴリ id: 1=食費, 3=交通費, 7=娯楽

@pytest.fixture
def five(db_path):
    conn = db.connect(db_path)
    db.init_db(conn)
    for day, memo, cid in [(1, "A", 3), (2, "B", 7), (3, "C", 1), (4, "D", 3), (5, "E", 1)]:
        db.add_expense(conn, THIS_MONTH.replace(day=day), 100 * day, cid, memo)
    conn.close()
    return ids_by_memo(db_path)


def assert_nothing_selected(at):
    assert at.session_state["selected_ids"] == set()
    assert table_default_rows(at) == []          # ブラウザに復元させる選択もない
    assert at.button(key="open_delete").label == "削除…"
    assert at.button(key="open_edit").disabled


def test_multi_delete_consecutive_rows_clears_selection(five, db_path):
    targets = [five["D"], five["C"], five["B"]]  # 位置 1〜3(連続)
    at = run_with_selection(targets)
    assert table_default_rows(at) == [1, 2, 3]
    delete_via_dialog(at, targets)

    assert list(table(at)["メモ"]) == ["E", "A"]
    assert_nothing_selected(at)


def test_multi_delete_separated_rows_leaves_no_row_selected(five, db_path):
    targets = [five["E"], five["B"]]  # 位置 0 と 3(離れている)
    at = run_with_selection(targets)
    assert table_default_rows(at) == [0, 3]
    delete_via_dialog(at, targets)

    assert list(table(at)["メモ"]) == ["D", "C", "A"]
    assert_nothing_selected(at)
    # 削除前に位置 0・3 にあった行が、繰り上がってきた別の行に引き継がれていない
    assert not (at.session_state["selected_ids"] & {five["D"], five["A"]})


def test_multi_delete_all_rows(five, db_path):
    targets = list(five.values())
    at = run_with_selection(targets)
    assert table_default_rows(at) == [0, 1, 2, 3, 4]
    delete_via_dialog(at, targets)

    assert not at.exception
    assert len(table(at)) == 0
    assert stored(db_path) == []
    assert at.session_state["selected_ids"] == set()
    assert table_default_rows(at) == []
    assert any("条件に合う明細はありません" in c.value for c in at.caption)


def test_multi_delete_advances_table_reset_counter(five, db_path):
    targets = [five["D"], five["B"]]
    at = run_with_selection(targets)
    generation = at.session_state["table_generation"]
    widget_before = table_widget_id(at)
    assert f"table_{generation}_" in widget_before

    delete_via_dialog(at, targets)

    assert at.session_state["table_generation"] == generation + 1
    assert f"table_{generation + 1}_" in table_widget_id(at)
    assert table_widget_id(at) != widget_before


def test_delete_dialog_excludes_rows_hidden_by_filter(five, db_path):
    at = run_with_selection([five["E"], five["D"], five["A"]])
    at.multiselect(key="filter_categories").set_value([1]).run()  # 食費だけ: E, C が表示
    assert list(table(at)["メモ"]) == ["E", "C"]
    assert at.session_state["selected_ids"] == {five["E"]}  # 隠れた D, A は選択から外れる

    at.button(key="open_delete").click().run()
    dialog_select = at.multiselect(key="delete_ids")
    assert dialog_select.value == [five["E"]]
    assert not any(memo in option for option in dialog_select.options for memo in ("  D", "  A"))
    at.button(key="confirm_delete").click().run()

    remaining = [r["memo"] for r in stored(db_path)]
    assert "E" not in remaining
    assert {"D", "A"} <= set(remaining)  # 隠れていた行は削除されない


def test_deleted_ids_do_not_come_back_after_register_and_edit(five, db_path):
    deleted = {five["D"], five["C"]}
    at = run_with_selection(list(deleted))
    delete_via_dialog(at, list(deleted))
    assert at.session_state["selected_ids"] == set()

    # 古い選択が紛れ込んだ状態を作っても(削除済み ID + E)、登録後には削除済み ID は残らない。
    # AppTest では表の行を選択できないので、selected_ids に直接入れる。表の key が変わらない
    # 再実行では表自身の状態(未選択)で上書きされるため、表示行が変わる「登録」の直前に入れる
    at.button(key="open_add").click().run()
    at.date_input(key="expense_date").set_value(THIS_MONTH.replace(day=6))
    at.text_input(key="amount").set_value("600")
    at.text_input(key="memo").set_value("F")
    at.session_state["selected_ids"] = deleted | {five["E"]}
    at.button(key=SUBMIT_ADD).click().run()
    assert not at.exception
    assert "F" in list(table(at)["メモ"])
    assert at.session_state["selected_ids"] == {five["E"]}
    assert not (at.session_state["selected_ids"] & deleted)

    # 続けて編集しても、削除済み ID は戻らない
    k = edit_keys(five["E"])
    at.button(key="open_edit").click().run()
    at.text_input(key=k["memo"]).set_value("E2")
    at.button(key=k["submit"]).click().run()
    assert not at.exception
    assert "E2" in list(table(at)["メモ"])
    assert at.session_state["selected_ids"] == {five["E"]}
    assert not (at.session_state["selected_ids"] & deleted)
    assert not ({r["id"] for r in stored(db_path)} & deleted)


# ---- 月別推移 ----
# seed: 当月 食費1000 / 交通費500 / 娯楽3000(計4500)、前月 食費2000

def trend_chart(at):
    """月別推移グラフ(棒と予算線)のデータを返す: (棒の DataFrame, 予算線の DataFrame or None)。"""
    import json

    from streamlit import dataframe_util

    for chart in at.get("vega_lite_chart"):
        frames = [dataframe_util.convert_arrow_bytes_to_pandas_df(d.data.data)
                  for d in chart.proto.datasets]
        bars = next((f for f in frames if "年月" in f.columns), None)
        if bars is None:
            continue
        marks = [layer["mark"]["type"] if isinstance(layer["mark"], dict) else layer["mark"]
                 for layer in json.loads(chart.proto.spec).get("layer", [])]
        budget = next((f for f in frames if "予算" in f.columns), None)
        assert ("rule" in marks) == (budget is not None)
        return bars, budget
    raise AssertionError("月別推移グラフが見つからない")


def test_trend_tab_default_six_months(seed, db_path):
    at = run_app()
    assert [t.label for t in at.tabs] == ["カテゴリ別", "月別推移"]
    assert at.segmented_control(key="trend_range").value == "6"

    bars, budget = trend_chart(at)
    expected_months = [period.shift_month(THIS_MONTH, i) for i in range(-5, 1)]
    assert list(bars["年月"]) == [f"{m.year}年{m.month}月" for m in expected_months]
    assert list(bars["金額"]) == [0, 0, 0, 0, 2000, 4500]   # 支出のない月は 0 円
    assert list(bars["金額表示"])[-2:] == ["¥2,000", "¥4,500"]
    assert budget is None


def test_trend_range_switch(seed, db_path):
    at = run_app()
    at.segmented_control(key="trend_range").set_value("12").run()
    assert len(trend_chart(at)[0]) == 12
    at.segmented_control(key="trend_range").set_value("all").run()
    bars, _ = trend_chart(at)
    assert list(bars["年月"]) == [f"{LAST_MONTH.year}年{LAST_MONTH.month}月",
                                  f"{THIS_MONTH.year}年{THIS_MONTH.month}月"]


def test_trend_follows_category_filter(seed, db_path):
    at = run_app()
    at.multiselect(key="filter_categories").set_value([3]).run()  # 交通費
    bars, _ = trend_chart(at)
    assert list(bars["金額"])[-2:] == [0, 500]
    at.multiselect(key="filter_categories").set_value([1, 3]).run()  # 食費 + 交通費
    assert list(trend_chart(at)[0]["金額"])[-2:] == [2000, 1500]


def test_trend_without_data(db_path):
    at = run_app()
    bars, _ = trend_chart(at)
    assert len(bars) == 6 and list(bars["金額"]) == [0] * 6


def test_trend_shows_total_budget_line(seed, db_path):
    set_budgets(db_path, total=4000)
    _, budget = trend_chart(run_app())
    assert list(budget["予算"]) == [4000]
    assert list(budget["予算表示"]) == ["¥4,000"]


def test_trend_tooltip_has_month_and_yen(seed, db_path):
    import json

    at = run_app()
    trend_chart(at)
    # spec の JSON は日本語が \uXXXX でエスケープされているので、読み込んでから探す
    specs = [json.loads(c.proto.spec) for c in at.get("vega_lite_chart")]
    spec = next(sp for sp in specs if "年月" in json.dumps(sp, ensure_ascii=False))
    bar_layer = spec["layer"][0] if "layer" in spec else spec  # 予算線がなければ単一のグラフ
    tooltip = bar_layer["encoding"]["tooltip"]
    assert [t["field"] for t in tooltip] == ["年月", "金額表示"]
    assert [t["title"] for t in tooltip] == ["年月", "金額"]


def test_trend_hides_total_budget_line_when_category_filtered(seed, db_path):
    """カテゴリで絞った推移に全体予算の線を重ねると誤解を招くので出さない(注記で伝える)。"""
    set_budgets(db_path, total=4000)
    at = run_app()
    at.multiselect(key="filter_categories").set_value([3]).run()
    _, budget = trend_chart(at)
    assert budget is None
    assert any("全体予算の線は表示していません" in c.value for c in at.caption)
