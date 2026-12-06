"""画面に出すユーザー入力が、HTML として解釈されず文字のまま表示されることのテスト。"""
from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from kakeibo import db, period

APP_PATH = str(Path(__file__).resolve().parents[1] / "app.py")
THIS_MONTH = period.shift_month(date.today(), 0)
SUBMIT_ADD = "FormSubmitter:add_form-登録"
DANGEROUS = '<script>alert("x")</script>" & <b>太字</b>'


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "test.db"
    monkeypatch.setenv("KAKEIBO_DB_PATH", str(path))
    return path


def run_app():
    at = AppTest.from_file(APP_PATH, default_timeout=10)
    at.run()
    assert not at.exception
    return at


def html_markdown(at):
    return [m.value for m in at.markdown]


def test_memo_with_html_is_shown_as_text(db_path):
    """<script> や " を含むメモを登録しても、一覧にはそのままの文字で出て、HTML にはならない。"""
    at = run_app()
    at.button(key="open_add").click().run()
    at.date_input(key="expense_date").set_value(THIS_MONTH)
    at.text_input(key="amount").set_value("100")
    at.text_input(key="memo").set_value(DANGEROUS)
    at.button(key=SUBMIT_ADD).click().run()
    assert not at.exception

    assert list(at.dataframe[0].value["メモ"]) == [DANGEROUS]
    assert not any("<script>" in v or "<b>" in v for v in html_markdown(at))


def test_category_name_with_html_is_escaped_in_budget_row(db_path):
    """カテゴリ名(予算の行に HTML として出る)は、エスケープされる。"""
    conn = db.connect(db_path)
    db.init_db(conn)
    with conn:
        conn.execute("UPDATE categories SET name = ? WHERE id = 1", (DANGEROUS,))
    db.add_expense(conn, THIS_MONTH, 500, 1, "memo")
    db.set_category_budget(conn, 1, 1000)
    conn.close()

    at = run_app()
    rows = [v for v in html_markdown(at) if 'class="budget-row' in v]
    assert len(rows) == 1
    escaped = "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;&quot; &amp; &lt;b&gt;太字&lt;/b&gt;"
    assert f'data-name="{escaped}"' in rows[0]
    assert f'<span class="budget-name">{escaped}</span>' in rows[0]
    assert "<script>" not in rows[0] and "<b>" not in rows[0]
