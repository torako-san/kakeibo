"""kakeibo の画面。ロジックは kakeibo パッケージに置き、ここでは呼び出して表示するだけ。"""
import html
import os
import sqlite3
import sys
from contextlib import closing
from datetime import date
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

# src レイアウトのパッケージを `streamlit run app.py` から import できるようにする
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from kakeibo import analytics, budget, csv_io, db, forms, money, period, selection  # noqa: E402

DB_PATH = os.environ.get("KAKEIBO_DB_PATH", db.DEFAULT_DB_PATH)

# ---- 見た目の設定(色・CSS はここにまとめる) ----

# カテゴリの色。カテゴリ id 順に割り当てる(グラフと表で共通)
CATEGORY_PALETTE = [
    "#F08A5D",  # 食費
    "#5DB7A5",  # 日用品
    "#5B8DEF",  # 交通費
    "#8E7CC3",  # 住居
    "#F2C14E",  # 光熱費
    "#4FB3D9",  # 通信費
    "#E8708F",  # 娯楽
    "#9CC25B",  # 衣服
    "#D9675F",  # 医療
    "#A0A6B1",  # その他
]

# 月別推移の期間: キー → (表示名, 月数。None は全期間)
TREND_RANGES = {"6": ("6か月", 6), "12": ("12か月", 12), "all": ("全期間", None)}

STYLE = """
<style>
.block-container { padding-top: 2.5rem; padding-bottom: 3rem; max-width: 1400px; }
[data-testid="stMetric"],
[class*="st-key-card-"] {
    background: #FFFFFF;
    border-radius: 14px;
    box-shadow: 0 1px 2px rgba(16, 24, 40, .04), 0 4px 14px rgba(16, 24, 40, .05);
}
[data-testid="stMetric"] { padding: 1rem 1.25rem; }
[class*="st-key-card-"] { padding: 1.25rem 1.5rem; }
[class*="st-key-month-nav"] [data-testid="stMarkdownContainer"],
.st-key-budget-header [data-testid="stMarkdownContainer"] { margin-bottom: 0; }
.st-key-budget-header .card-title { margin: 0; }
.month-label {
    font-size: 1.35rem; font-weight: 700; min-width: 8.5rem; text-align: center;
}
.st-key-table-footer button p { white-space: nowrap; }
.card-title { font-size: 1.05rem; font-weight: 700; margin: 0 0 .25rem; }
/* 予算の進捗 */
.budget-row { margin: .15rem 0 .6rem; }
.budget-head, .budget-foot { display: flex; justify-content: space-between; gap: .75rem; }
.budget-head { font-size: .92rem; }
.budget-name { font-weight: 600; }
.budget-amounts { font-variant-numeric: tabular-nums; color: #4B5563; }
.budget-bar {
    height: 8px; background: #E9ECF3; border-radius: 999px; overflow: hidden; margin: .35rem 0 .2rem;
}
.budget-fill { height: 100%; border-radius: 999px; background: #4F46E5; }
.budget-foot { font-size: .8rem; color: #6B7280; font-variant-numeric: tabular-nums; }
.level-warning .budget-fill { background: #F59E0B; }
.level-warning .budget-left { color: #B45309; font-weight: 600; }
.level-over .budget-fill { background: #E5484D; }
.level-over .budget-left { color: #C9242B; font-weight: 600; }
/* 予算ダイアログ: 保存はボタンで行うので、入力欄内の「Press Enter to submit form」を出さない。
   2列の狭い入力欄では、この案内がプレースホルダや入力値に重なるため */
.st-key-budget-dialog [data-testid="InputInstructions"] { display: none; }
</style>
"""

st.set_page_config(page_title="kakeibo", page_icon="💴", layout="wide")
st.markdown(STYLE, unsafe_allow_html=True)


def open_db():
    """1回の処理ごとに接続を開いて閉じる(ダイアログ内からも使う)。"""
    return closing(db.connect(DB_PATH))


def yen(amount: int) -> str:
    return f"¥{amount:,}"


def budget_row_html(name: str, status: budget.BudgetStatus, data_name: str | None = None) -> str:
    """予算の進捗1行(名前・使用額/予算・進捗バー・残りまたは超過額)の HTML。"""
    left = (
        f"{yen(status.over)} 超過" if status.level is budget.Level.OVER
        else f"残り {yen(status.remaining)}"
    )
    return (
        f'<div class="budget-row level-{status.level.value}" '
        f'data-name="{html.escape(data_name or name)}">'
        f'<div class="budget-head"><span class="budget-name">{html.escape(name)}</span>'
        f'<span class="budget-amounts">{yen(status.spent)} / {yen(status.budget)}</span></div>'
        f'<div class="budget-bar"><div class="budget-fill" style="width: {status.progress:.1%}">'
        f"</div></div>"
        f'<div class="budget-foot"><span>{status.percent}%</span>'
        f'<span class="budget-left">{left}</span></div>'
        f"</div>"
    )


def conversion_note(raw: str, amount: int) -> str:
    """入力と正規化後の金額が見た目上ちがうとき、確認用の注記を返す。"""
    entered = (raw or "").strip()
    return "" if entered == str(amount) else f"(入力「{entered}」→ {yen(amount)} として保存)"


def notify(message: str, kind: str = "success") -> None:
    """ダイアログを閉じたあとの再実行で表示するメッセージを予約する。"""
    st.session_state.flash = (kind, message)


def reset_table_selection() -> None:
    """削除・一括操作のあと: すべて未選択に戻し、表のウィジェットの状態も作り直させる。"""
    st.session_state.selected_ids, st.session_state.table_generation = selection.reset(
        st.session_state.get("table_generation", 0)
    )


def go_month(n: int | None) -> None:
    """月ナビのコールバック。n=None で今月に戻る。明細の期間も連動させる。"""
    current = st.session_state.month
    st.session_state.month = period.shift_month(date.today() if n is None else current, n or 0)
    st.session_state.period = period.month_bounds(st.session_state.month)


# ---- ダイアログ ----

@st.dialog("支出を登録")
def add_dialog(categories: dict[int, str]) -> None:
    with st.form("add_form", border=False):
        expense_date = st.date_input("日付", value=date.today(), key="expense_date")
        # 数値入力欄(type="number")は、ブラウザが数値と認めない入力を空として扱い、
        # 既定値で保存されてしまう。文字列で受け取り money.parse_amount で正規化する
        amount_text = st.text_input(
            "金額(円)", placeholder="例: 1200(全角・¥・カンマも可)", key="amount"
        )
        category_id = st.selectbox(
            "カテゴリ", options=list(categories), format_func=categories.get, key="category"
        )
        memo = st.text_input("メモ", placeholder="例: ランチ", key="memo")
        submitted = st.form_submit_button("登録", type="primary", width="stretch")

    if submitted:
        try:
            amount = money.parse_amount(amount_text)
            with open_db() as conn:
                db.add_expense(conn, expense_date, amount, category_id, memo)
        except ValueError as e:
            st.error(f"登録できませんでした: {e}")
        else:
            notify(
                f"{expense_date:%m/%d} {categories[category_id]} {yen(amount)} を登録しました"
                + conversion_note(amount_text, amount)
            )
            st.rerun()


@st.dialog("明細を編集", on_dismiss="rerun")
def edit_dialog(expense: dict, categories: dict[int, str]) -> None:
    # key に支出 ID を含め、別の支出を編集したときに入力値が引き継がれないようにする
    eid = expense["id"]
    values = forms.form_defaults(expense)
    options = list(categories)
    with st.form(f"edit_form_{eid}", border=False):
        expense_date = st.date_input("日付", value=values["expense_date"], key=f"edit_date_{eid}")
        amount_text = st.text_input(
            "金額(円)", value=str(values["amount"]), key=f"edit_amount_{eid}",
            placeholder="例: 1200(全角・¥・カンマも可)",
        )
        category_id = st.selectbox(
            "カテゴリ", options=options, format_func=categories.get, key=f"edit_category_{eid}",
            index=options.index(values["category_id"]) if values["category_id"] in options else 0,
        )
        memo = st.text_input("メモ", value=values["memo"], key=f"edit_memo_{eid}")
        submitted = st.form_submit_button("保存", type="primary", width="stretch")

    if submitted:
        try:
            amount = money.parse_amount(amount_text)
            with open_db() as conn:
                updated = db.update_expense(conn, eid, expense_date, amount, category_id, memo)
        except ValueError as e:
            st.error(f"保存できませんでした: {e}")
            return
        if updated:
            notify(
                f"{expense_date:%m/%d} {categories[category_id]} {yen(amount)} に更新しました"
                + conversion_note(amount_text, amount)
            )
        else:
            notify("この明細は既に削除されています。編集内容は保存されませんでした。", "error")
        st.rerun()


@st.dialog("予算の設定", on_dismiss="rerun")
def budget_dialog(
    categories: dict[int, str], category_budgets: list[dict], total_budget: int | None
) -> None:
    current = {b["category_id"]: b["amount"] for b in category_budgets}
    # key は CSS(STYLE)で予算ダイアログだけを対象にするために付ける
    with st.container(key="budget-dialog"):
        st.caption(
            "予算は毎月同じ金額を使います。空欄にすると予算なし(設定の削除)になります。"
            "全角・¥・カンマも入力できます。"
        )
        with st.form("budget_form", border=False):
            total_text = st.text_input(
                "全体の月額予算(円)", value="" if total_budget is None else str(total_budget),
                placeholder="未設定", key="budget_total",
            )
            st.markdown("**カテゴリ別の月額予算(円)**")
            cols = st.columns(2)
            category_texts = {
                cid: cols[i % 2].text_input(
                    name, value=str(current[cid]) if cid in current else "",
                    placeholder="未設定", key=f"budget_cat_{cid}",
                )
                for i, (cid, name) in enumerate(categories.items())
            }
            submitted = st.form_submit_button("保存", type="primary", width="stretch")

    if submitted:
        values, errors = forms.parse_budget_inputs({"total": total_text, **category_texts})
        if errors:
            labels = {"total": "全体", **categories}
            st.error(
                "保存できませんでした。次の項目を直してください。\n\n"
                + "\n".join(f"- {labels[key]}: {message}" for key, message in errors.items())
            )
            return
        total = values.pop("total")
        try:
            # 全項目を1回のトランザクションで反映する(途中で失敗したら何も変わらない)
            with open_db() as conn:
                db.save_budgets(conn, total=total, category_amounts=values)
        except ValueError as e:
            st.error(f"保存できませんでした: {e}")
            return
        except sqlite3.Error:
            st.error("保存できませんでした。データベースの書き込みに失敗したため、予算は変更していません。")
            return
        notify("予算を保存しました")
        st.rerun()


@st.dialog("CSVの取り込み", width="large", on_dismiss="rerun")
def import_dialog(categories: dict[int, str]) -> None:
    st.caption(
        "1行目に列名「日付,金額,カテゴリ,メモ」が必要です(メモは省略可)。"
        "日付は YYYY-MM-DD / YYYY/MM/DD、文字コードは UTF-8 / Shift_JIS、5MB・10,000行まで。"
        "カテゴリは既存の名前と完全に一致するものだけ取り込めます。"
    )
    uploaded = st.file_uploader("CSVファイル", type=["csv"], key="import_file")
    if uploaded is None:
        return

    try:
        result = csv_io.parse_csv(
            uploaded.getvalue(), {name: cid for cid, name in categories.items()}
        )
    except csv_io.CsvError as e:
        st.error(f"読み込めませんでした: {e}")
        return
    dates = [r.expense_date for r in result.rows]
    with open_db() as conn:
        existing = db.list_expenses(conn, start=min(dates), end=max(dates)) if dates else []
    plan = csv_io.build_plan(result, existing)

    summary = st.container()  # 件数は重複の選択を反映してから表示する
    st.caption(f"文字コード: {plan.encoding}")
    include_duplicates = st.checkbox(
        f"既存と重複している{len(plan.duplicates)}件も取り込む",
        key="import_include_dups", disabled=not plan.duplicates,
        help="日付・金額・カテゴリ・メモがすべて同じ支出が既にある行です",
    )
    to_import = plan.rows_to_import(include_duplicates)
    with summary:
        col_new, col_dup, col_err = st.columns(3)
        col_new.metric("取り込み予定", f"{len(to_import)}件", border=True)
        col_dup.metric("重複", f"{len(plan.duplicates)}件", border=True)
        col_err.metric("エラー", f"{len(plan.errors)}件", border=True)

    if plan.errors:
        st.error("エラーの行があるため取り込めません。CSV を直してから、もう一度選んでください。")
        st.dataframe(
            pd.DataFrame({"行": [e.line for e in plan.errors],
                          "内容": [e.message for e in plan.errors]}),
            hide_index=True, width="stretch", height=min(38 + 35 * len(plan.errors), 280),
        )
    if plan.rows:
        duplicate_lines = {r.line for r in plan.duplicates}
        st.markdown("**プレビュー(先頭5件)**")
        st.dataframe(
            pd.DataFrame({
                "行番号": [r.line for r in plan.rows[:5]],
                "日付": [r.expense_date for r in plan.rows[:5]],
                "カテゴリ": [r.category_name for r in plan.rows[:5]],
                "メモ": [r.memo for r in plan.rows[:5]],
                "金額": [r.amount for r in plan.rows[:5]],
                "状態": ["重複" if r.line in duplicate_lines else "新規" for r in plan.rows[:5]],
            }),
            hide_index=True, width="stretch",
            column_config={"金額": st.column_config.NumberColumn(format="yen")},
        )
    elif not plan.errors:
        st.info("取り込める行がありません。")

    if st.button(
        f"{len(to_import)}件を取り込む", key="confirm_import", type="primary", width="stretch",
        disabled=not plan.can_import or not to_import,
    ):
        try:
            # 1回のトランザクションで追加する(途中で失敗したら何も追加しない)
            with open_db() as conn:
                added = db.add_expenses(
                    conn, [(r.expense_date, r.amount, r.category_id, r.memo) for r in to_import]
                )
        except (ValueError, sqlite3.Error):
            st.error("取り込めませんでした。データベースへの書き込みに失敗したため、何も取り込んでいません。")
            return
        reset_table_selection()
        skipped = len(plan.rows) - added
        notify(f"{added}件を取り込みました" + (f"(重複 {skipped}件は取り込んでいません)" if skipped else ""))
        st.rerun()


@st.dialog("明細を削除")
def delete_dialog(expenses: list[dict], selected_ids: list[int]) -> None:
    by_id = {e["id"]: e for e in expenses}
    ids = st.multiselect(
        "削除する明細",
        options=list(by_id),
        default=[i for i in selected_ids if i in by_id],
        format_func=lambda i: (
            f"{by_id[i]['date']}  {by_id[i]['category_name']}  "
            f"{yen(by_id[i]['amount'])}  {by_id[i]['memo']}"
        ),
        placeholder="削除する明細を選んでください",
        key="delete_ids",
    )
    st.warning("削除すると元に戻せません。よろしいですか?")
    col_cancel, col_ok = st.columns(2)
    if col_cancel.button("キャンセル", key="cancel_delete", width="stretch"):
        st.rerun()
    if col_ok.button("削除する", key="confirm_delete", type="primary", width="stretch"):
        if not ids:
            st.error("削除する明細を選んでください。")
            return
        with open_db() as conn:
            deleted = sum(db.delete_expense(conn, i) for i in ids)
        reset_table_selection()
        notify(f"{deleted}件を削除しました")
        st.rerun()


# ---- 状態の初期化・データ取得 ----

# 表で選択中の支出 ID。選択状態はここ1か所で管理する(表の行位置では持たない)
if "selected_ids" not in st.session_state:
    st.session_state.selected_ids = set()
if "table_generation" not in st.session_state:
    st.session_state.table_generation = 0
if "month" not in st.session_state:
    st.session_state.month = period.shift_month(date.today(), 0)
month: date = st.session_state.month
month_start, month_end = period.month_bounds(month)
prev_start, prev_end = period.month_bounds(period.shift_month(month, -1))

with open_db() as conn:
    db.init_db(conn)
    categories = {c["id"]: c["name"] for c in db.list_categories(conn)}
    current = db.summarize(conn, month_start, month_end)
    previous = db.summarize(conn, prev_start, prev_end)
    by_category = db.sum_by_category(conn, month_start, month_end)
    category_budgets = db.list_category_budgets(conn)
    all_count = db.summarize(conn)["count"]
    total_budget = db.get_total_budget(conn)

colors = {
    name: CATEGORY_PALETTE[i % len(CATEGORY_PALETTE)]
    for i, name in enumerate(categories.values())
}

if flash := st.session_state.pop("flash", None):
    kind, message = flash
    if kind == "error":
        st.error(message, icon=":material/error:")
    else:
        st.toast(message, icon="✅")

# ---- ヘッダー・月ナビ ----

col_title, col_add = st.columns([4, 1], vertical_alignment="center")
col_title.title("💴 kakeibo")
if col_add.button("＋ 支出を登録", key="open_add", type="primary", width="stretch"):
    add_dialog(categories)

with st.container(horizontal=True, vertical_alignment="center", key="month-nav"):
    st.button("◀", key="prev_month", on_click=go_month, args=(-1,), help="前月")
    st.markdown(f"<div class='month-label'>{month.year}年{month.month}月</div>",
                unsafe_allow_html=True)
    st.button("▶", key="next_month", on_click=go_month, args=(1,), help="次月")
    st.button("今月", key="this_month", on_click=go_month, args=(None,), type="tertiary",
              disabled=month == period.shift_month(date.today(), 0))

# ---- サマリーカード ----

rate = analytics.change_rate(current["total"], previous["total"])
col_total, col_count, col_rate = st.columns(3)
col_total.metric("支出合計", yen(current["total"]), border=True, height="stretch")
col_count.metric("件数", f"{current['count']}件", border=True, height="stretch")
if rate is None:
    col_rate.metric(
        "前月比", "—", help="前月の支出がないため比較できません", border=True, height="stretch"
    )
else:
    col_rate.metric(
        "前月比", f"{rate:+.1%}",
        delta=f"{current['total'] - previous['total']:+,}円", delta_color="inverse",
        help=f"前月の支出合計: {yen(previous['total'])}", border=True, height="stretch",
    )

# 全体予算(設定されているときだけ)
if total_budget is not None:
    with st.container(key="card-total-budget"):
        st.markdown(
            budget_row_html(
                f"全体予算({month.month}月)", budget.evaluate(current["total"], total_budget),
                data_name="__total__",
            ),
            unsafe_allow_html=True,
        )

# ---- グラフ・予算・明細 ----

col_chart, col_table = st.columns([2, 3], gap="medium")

with col_chart, st.container(key="card-chart"):
    # 縦に長くならないよう、カテゴリ別と月別推移はタブで切り替える
    tab_category, tab_trend = st.tabs(["カテゴリ別", "月別推移"])

with tab_category:
    if not by_category:
        st.caption("この月の支出はまだありません。")
    else:
        chart_df = pd.DataFrame(by_category, columns=["カテゴリ", "金額"])
        names = list(chart_df["カテゴリ"])
        donut = (
            alt.Chart(chart_df)
            .mark_arc(innerRadius=78, outerRadius=128, cornerRadius=4, padAngle=0.012)
            .encode(
                theta=alt.Theta("金額:Q", stack=True),
                order=alt.Order("金額:Q", sort="descending"),
                color=alt.Color(
                    "カテゴリ:N",
                    scale=alt.Scale(domain=names, range=[colors[n] for n in names]),
                    legend=alt.Legend(title=None, orient="bottom", columns=3),
                ),
                tooltip=["カテゴリ:N", alt.Tooltip("金額:Q", format=",", title="金額(円)")],
            )
        )
        center = alt.Chart(pd.DataFrame({"t": [yen(current["total"])]})).mark_text(
            fontSize=22, fontWeight="bold", color="#1F2937"
        ).encode(text="t:N")
        st.altair_chart(
            (donut + center).properties(height=340, background="transparent"), width="stretch"
        )

with tab_trend:
    trend_range = st.segmented_control(
        "期間", options=list(TREND_RANGES), format_func=lambda k: TREND_RANGES[k][0],
        default="6", required=True, key="trend_range", label_visibility="collapsed",
    )
    # カテゴリの絞り込み(明細の検索バー)は、この後で描画されるため session_state から読む
    trend_categories = st.session_state.get("filter_categories") or []
    with open_db() as conn:
        monthly = db.sum_by_month_in_categories(conn, trend_categories)
    trend = analytics.monthly_trend(monthly, TREND_RANGES[trend_range][1], date.today())
    trend_df = pd.DataFrame({
        "年月": [analytics.month_label(m) for m, _ in trend],
        "金額": [total for _, total in trend],
        "金額表示": [yen(total) for _, total in trend],
        "表示中の月": [m == month for m, _ in trend],
    })
    bars = alt.Chart(trend_df).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4).encode(
        # 月の並びは明示する。sort=None(データ順)だと、期間を切り替えてグラフが更新されたときに
        # 前の期間の並びが残り、月が時系列順にならないことがある
        x=alt.X("年月:N", sort=list(trend_df["年月"]), title=None,
                axis=alt.Axis(labelAngle=-40, labelOverlap=True)),
        # 目盛りは「¥25,000」形式(既定のままだと「2.5e+4」になる)
        y=alt.Y("金額:Q", title=None,
                axis=alt.Axis(labelExpr="'¥' + format(datum.value, ',')", tickMinStep=1)),
        # 月ナビで表示中の月を濃く
        color=alt.condition("datum['表示中の月']", alt.value("#4F46E5"), alt.value("#A5B4FC")),
        tooltip=[alt.Tooltip("年月:N", title="年月"), alt.Tooltip("金額表示:N", title="金額")],
    )
    notes = [
        "カテゴリ: " + "・".join(categories[c] for c in trend_categories if c in categories)
        if trend_categories else "すべてのカテゴリ"
    ]
    trend_chart = bars
    if total_budget is not None and not trend_categories:
        budget_df = pd.DataFrame({"予算": [total_budget], "予算表示": [yen(total_budget)]})
        trend_chart = bars + alt.Chart(budget_df).mark_rule(
            color="#E5484D", strokeDash=[6, 4], size=2
        ).encode(y="予算:Q", tooltip=[alt.Tooltip("予算表示:N", title="全体予算")])
        notes.append(f"赤い破線: 全体予算 {yen(total_budget)}")
    elif total_budget is not None:
        notes.append("カテゴリで絞り込み中のため、全体予算の線は表示していません")
    st.altair_chart(
        trend_chart.properties(height=320, background="transparent"), width="stretch"
    )
    st.caption(" / ".join(notes))

with col_chart, st.container(key="card-budget"):
    with st.container(horizontal=True, vertical_alignment="center",
                      horizontal_alignment="distribute", key="budget-header"):
        st.markdown("<p class='card-title'>予算</p>", unsafe_allow_html=True)
        if st.button("予算を設定", key="open_budget", icon=":material/tune:", type="tertiary"):
            budget_dialog(categories, category_budgets, total_budget)
    statuses = budget.evaluate_categories(category_budgets, dict(by_category))
    if not statuses:
        st.caption("カテゴリ別の予算は未設定です。「予算を設定」から設定できます。")
    for name, status in statuses:
        st.markdown(budget_row_html(name, status), unsafe_allow_html=True)

with col_table, st.container(key="card-table"):
    st.markdown("<p class='card-title'>明細</p>", unsafe_allow_html=True)

    # 検索バー
    if "period" not in st.session_state:
        st.session_state.period = (month_start, month_end)
    col_kw, col_cat, col_period = st.columns([3, 3, 3])
    keyword = col_kw.text_input(
        "キーワード", placeholder="メモを検索", icon=":material/search:", key="keyword"
    )
    category_ids = col_cat.multiselect(
        "カテゴリ", options=list(categories), format_func=categories.get,
        placeholder="すべて", key="filter_categories",
    )
    selected_period = col_period.date_input("期間", key="period")
    start = selected_period[0] if len(selected_period) > 0 else None
    end = selected_period[1] if len(selected_period) > 1 else None

    filters = dict(start=start, end=end, category_ids=category_ids, keyword=keyword.strip())
    with open_db() as conn:
        expenses = db.list_expenses(conn, **filters)
        found = db.summarize(conn, **filters)

    table_df = pd.DataFrame(
        {
            "日付": pd.to_datetime([e["date"] for e in expenses]),
            "カテゴリ": [[e["category_name"]] for e in expenses],
            "メモ": [e["memo"] for e in expenses],
            "金額": pd.Series([e["amount"] for e in expenses], dtype="int64"),
        }
    )
    # 選択は支出 ID(selected_ids)で持ち、表の位置ベースの状態は key で作り直す
    # (詳しくは kakeibo.selection)
    visible_ids = [e["id"] for e in expenses]
    st.session_state.selected_ids = selection.prune(st.session_state.selected_ids, visible_ids)
    event = st.dataframe(
        table_df,
        hide_index=True,
        width="stretch",
        height=380,
        key=selection.table_key(visible_ids, st.session_state.table_generation),
        on_select="rerun",
        selection_mode="multi-row",
        selection_default={
            "selection": {"rows": selection.default_rows(st.session_state.selected_ids, visible_ids)}
        },
        column_config={
            "日付": st.column_config.DateColumn(format="YYYY/MM/DD", width=110),
            "カテゴリ": st.column_config.MultiselectColumn(
                options=list(colors), color=list(colors.values()), width="small"
            ),
            "メモ": st.column_config.TextColumn(),
            "金額": st.column_config.NumberColumn(format="yen", width=100),
        },
    )
    st.session_state.selected_ids = selection.ids_from_rows(visible_ids, event.selection.rows)
    selected_ids = [eid for eid in visible_ids if eid in st.session_state.selected_ids]

    # 横並びのコンテナ。ボタンは文字幅ぶん確保し、入りきらない幅では次の行へ折り返す
    with st.container(horizontal=True, vertical_alignment="center", key="table-footer"):
        st.caption(
            f"{found['count']}件 / 合計 {yen(found['total'])}"
            + ("" if expenses else " ― 条件に合う明細はありません")
            + ("" if not expenses or selected_ids else " ― 行を選択して編集・削除できます"),
            width="stretch",
        )
        if st.button("編集", key="open_edit", icon=":material/edit:", width="content",
                     disabled=len(selected_ids) != 1, help="1件だけ選択すると編集できます"):
            edit_dialog(next(e for e in expenses if e["id"] == selected_ids[0]), categories)
        delete_label = f"削除({len(selected_ids)}件)" if selected_ids else "削除…"
        if st.button(delete_label, key="open_delete", icon=":material/delete:",
                     width="content", disabled=not expenses):
            delete_dialog(expenses, selected_ids)

with col_table, st.container(key="card-csv"):
    st.markdown("<p class='card-title'>CSV</p>", unsafe_allow_html=True)
    col_export, col_import = st.columns(2, gap="medium")
    with col_export:
        scope_labels = {"filtered": f"表示中の明細({len(expenses)}件)", "all": f"全件({all_count}件)"}
        scope = st.radio(
            "書き出す範囲", options=list(scope_labels), format_func=scope_labels.get,
            key="export_scope", horizontal=True,
        )
        if scope == "all":
            with open_db() as conn:
                export_rows = db.list_expenses(conn)
        else:
            export_rows = expenses
        st.download_button(
            "CSVをダウンロード",
            data=csv_io.export_csv(reversed(export_rows)),  # 日付の古い順
            file_name=f"kakeibo_{scope}_{date.today():%Y%m%d}.csv",
            mime="text/csv", key="export_csv", icon=":material/download:", on_click="ignore",
        )
    with col_import:
        st.caption("CSV から支出をまとめて登録します。取り込む前に内容を確認できます。")
        if st.button("CSVを取り込む…", key="open_import", icon=":material/upload:"):
            import_dialog(categories)
