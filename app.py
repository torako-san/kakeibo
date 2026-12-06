"""kakeibo の画面。ロジックは kakeibo パッケージに置き、ここでは呼び出して表示するだけ。"""
import sys
from datetime import date
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

# src レイアウトのパッケージを `streamlit run app.py` から import できるようにする
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from kakeibo import analytics, budget, db_session, period, selection  # noqa: E402
from kakeibo.errors import NotFoundError, StorageError, ValidationError  # noqa: E402
from kakeibo.schemas import (  # noqa: E402
    BudgetIn, BudgetSettings, BudgetStatus, ExpenseFilter, ExpenseIn, ExpenseOut, YearMonth,
)
from kakeibo.services import budgets as budget_service  # noqa: E402
from kakeibo.services import categories as category_service  # noqa: E402
from kakeibo.services import csv_files as csv_service  # noqa: E402
from kakeibo.services import expenses as expense_service  # noqa: E402
from kakeibo.services import reports  # noqa: E402
from kakeibo.ui import forms as ui_forms  # noqa: E402
from kakeibo.ui import assets  # noqa: E402

# ---- 見た目の設定(色はここにまとめる。CSS・HTML は src/kakeibo/ui/ にある) ----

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

# 月別推移の期間の表示名。キーと月数は kakeibo.services.reports.TREND_RANGES
TREND_LABELS = {"6": "6か月", "12": "12か月", "all": "全期間"}


st.set_page_config(page_title="kakeibo", page_icon="💴", layout="wide")
# CSS は src/kakeibo/ui/static/style.css、HTML の断片は src/kakeibo/ui/templates/ に置く
st.markdown(assets.style_tag(), unsafe_allow_html=True)


def open_db():
    """1回の処理ごとに接続を開いて閉じる(ダイアログ内からも使う)。"""
    # 接続の作り方(DB のパスは環境変数 KAKEIBO_DB)は db_session に1か所でまとめている
    return db_session.session()


def yen(amount: int) -> str:
    return f"¥{amount:,}"


def budget_row_html(name: str, status: BudgetStatus, data_name: str | None = None) -> str:
    """予算の進捗1行(名前・使用額/予算・進捗バー・残りまたは超過額)の HTML。"""
    left = (
        f"{yen(status.over)} 超過" if status.level is budget.Level.OVER
        else f"残り {yen(status.remaining)}"
    )
    return assets.render(
        "budget_row.html",
        level=status.level.value, data_name=data_name or name, name=name,
        spent=yen(status.spent), budget=yen(status.budget),
        progress=f"{status.progress:.1%}", percent=status.percent, left=left,
    )


def conversion_note(raw: str, amount: int) -> str:
    """入力と正規化後の金額が見た目上ちがうとき、確認用の注記を返す。"""
    entered = (raw or "").strip()
    return "" if entered == str(amount) else f"(入力「{entered}」→ {yen(amount)} として保存)"


def first_error(error: ValidationError) -> str:
    """ValidationError の最初の項目の理由(これまでの画面と同じく、1つだけ表示する)。"""
    return next(iter(error.errors.values()))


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
        # 既定値で保存されてしまう。文字列で受け取り、サービス層で正規化する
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
            with open_db() as conn:
                saved = expense_service.create_expense(
                    conn, ExpenseIn(expense_date, amount_text, category_id, memo)
                )
        except ValidationError as e:
            st.error(f"登録できませんでした: {first_error(e)}")
        else:
            notify(
                f"{saved.date:%m/%d} {saved.category_name} {yen(saved.amount)} を登録しました"
                + conversion_note(amount_text, saved.amount)
            )
            st.rerun()


@st.dialog("明細を編集", on_dismiss="rerun")
def edit_dialog(expense: ExpenseOut, categories: dict[int, str]) -> None:
    # key に支出 ID を含め、別の支出を編集したときに入力値が引き継がれないようにする
    eid = expense.id
    values = ui_forms.edit_form_defaults(expense)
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
            with open_db() as conn:
                saved = expense_service.update_expense(
                    conn, eid, ExpenseIn(expense_date, amount_text, category_id, memo)
                )
        except ValidationError as e:
            st.error(f"保存できませんでした: {first_error(e)}")
            return
        except NotFoundError:
            notify("この明細は既に削除されています。編集内容は保存されませんでした。", "error")
        else:
            notify(
                f"{saved.date:%m/%d} {saved.category_name} {yen(saved.amount)} に更新しました"
                + conversion_note(amount_text, saved.amount)
            )
        st.rerun()


@st.dialog("予算の設定", on_dismiss="rerun")
def budget_dialog(categories: dict[int, str], settings: BudgetSettings) -> None:
    current = {b.category_id: b.amount for b in settings.categories}
    total_budget = settings.total
    # key は CSS(ui/static/style.css)で予算ダイアログだけを対象にするために付ける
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
        try:
            # 全項目を1回のトランザクションで反映する(途中で失敗したら何も変わらない)
            with open_db() as conn:
                budget_service.save_budgets(
                    conn, BudgetIn(total=total_text, categories=category_texts)
                )
        except ValidationError as e:
            labels = {
                budget_service.TOTAL_FIELD: "全体",
                **{budget_service.category_field(cid): name for cid, name in categories.items()},
            }
            st.error(
                "保存できませんでした。次の項目を直してください。\n\n"
                + "\n".join(f"- {labels.get(key, key)}: {message}"
                             for key, message in e.errors.items())
            )
            return
        except StorageError:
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

    data = uploaded.getvalue()
    try:
        with open_db() as conn:
            preview = csv_service.preview_import(conn, data)  # DB は変更しない
    except ValidationError as e:
        st.error(f"読み込めませんでした: {first_error(e)}")
        return

    summary = st.container()  # 件数は重複の選択を反映してから表示する
    st.caption(f"文字コード: {preview.encoding}")
    include_duplicates = st.checkbox(
        f"既存と重複している{preview.duplicate_count}件も取り込む",
        key="import_include_dups", disabled=not preview.duplicate_count,
        help="日付・金額・カテゴリ・メモがすべて同じ支出が既にある行です",
    )
    to_import = preview.count_to_import(include_duplicates)
    with summary:
        col_new, col_dup, col_err = st.columns(3)
        col_new.metric("取り込み予定", f"{to_import}件", border=True)
        col_dup.metric("重複", f"{preview.duplicate_count}件", border=True)
        col_err.metric("エラー", f"{len(preview.errors)}件", border=True)

    if preview.errors:
        st.error("エラーの行があるため取り込めません。CSV を直してから、もう一度選んでください。")
        st.dataframe(
            pd.DataFrame({"行": [e.line for e in preview.errors],
                          "内容": [e.message for e in preview.errors]}),
            hide_index=True, width="stretch", height=min(38 + 35 * len(preview.errors), 280),
        )
    if preview.head:
        st.markdown(f"**プレビュー(先頭{csv_service.HEAD_ROWS}件)**")
        st.dataframe(
            pd.DataFrame({
                "行番号": [r.line for r in preview.head],
                "日付": [r.date for r in preview.head],
                "カテゴリ": [r.category_name for r in preview.head],
                "メモ": [r.memo for r in preview.head],
                "金額": [r.amount for r in preview.head],
                "状態": ["重複" if r.duplicate else "新規" for r in preview.head],
            }),
            hide_index=True, width="stretch",
            column_config={"金額": st.column_config.NumberColumn(format="yen")},
        )
    elif not preview.errors:
        st.info("取り込める行がありません。")

    if st.button(
        f"{to_import}件を取り込む", key="confirm_import", type="primary", width="stretch",
        disabled=not preview.can_import or not to_import,
    ):
        try:
            # 検証と重複判定をやり直してから、1回のトランザクションで追加する
            # (途中で失敗したら何も追加しない)
            with open_db() as conn:
                result = csv_service.import_csv(conn, data, include_duplicates)
        except StorageError:
            st.error("取り込めませんでした。データベースへの書き込みに失敗したため、何も取り込んでいません。")
            return
        except ValidationError as e:  # プレビューのあとでカテゴリなどが変わった場合
            st.error(f"取り込めませんでした: {first_error(e)}")
            return
        reset_table_selection()
        skipped = result.skipped_duplicates
        notify(
            f"{result.added}件を取り込みました"
            + (f"(重複 {skipped}件は取り込んでいません)" if skipped else "")
        )
        st.rerun()


@st.dialog("明細を削除")
def delete_dialog(expenses: list[ExpenseOut], selected_ids: list[int]) -> None:
    by_id = {e.id: e for e in expenses}
    ids = st.multiselect(
        "削除する明細",
        options=list(by_id),
        default=[i for i in selected_ids if i in by_id],
        format_func=lambda i: (
            f"{by_id[i].date}  {by_id[i].category_name}  "
            f"{yen(by_id[i].amount)}  {by_id[i].memo}"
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
            deleted = expense_service.delete_expenses(conn, ids)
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
current_month = YearMonth.from_date(month)

db_session.initialize()
with open_db() as conn:
    categories = {c.id: c.name for c in category_service.list_categories(conn)}
    summary = reports.month_summary(conn, current_month)
    by_category = reports.category_totals(conn, current_month)
    budget_settings = budget_service.get_budget_settings(conn)
    budget_overview = budget_service.budget_overview(conn, current_month)
    all_count = expense_service.summarize_expenses(conn).count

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
    st.markdown(assets.render("month_label.html", label=f"{month.year}年{month.month}月"),
                unsafe_allow_html=True)
    st.button("▶", key="next_month", on_click=go_month, args=(1,), help="次月")
    st.button("今月", key="this_month", on_click=go_month, args=(None,), type="tertiary",
              disabled=month == period.shift_month(date.today(), 0))

# ---- サマリーカード ----

rate = summary.change_rate
col_total, col_count, col_rate = st.columns(3)
col_total.metric("支出合計", yen(summary.total), border=True, height="stretch")
col_count.metric("件数", f"{summary.count}件", border=True, height="stretch")
if rate is None:
    col_rate.metric(
        "前月比", "—", help="前月の支出がないため比較できません", border=True, height="stretch"
    )
else:
    col_rate.metric(
        "前月比", f"{rate:+.1%}",
        delta=f"{summary.difference:+,}円", delta_color="inverse",
        help=f"前月の支出合計: {yen(summary.previous_total)}", border=True, height="stretch",
    )

# 全体予算(設定されているときだけ)
if budget_overview.total is not None:
    with st.container(key="card-total-budget"):
        st.markdown(
            budget_row_html(
                f"全体予算({month.month}月)", budget_overview.total,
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
        chart_df = pd.DataFrame(
            [(c.category_name, c.total) for c in by_category], columns=["カテゴリ", "金額"]
        )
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
        center = alt.Chart(pd.DataFrame({"t": [yen(summary.total)]})).mark_text(
            fontSize=22, fontWeight="bold", color="#1F2937"
        ).encode(text="t:N")
        st.altair_chart(
            (donut + center).properties(height=340, background="transparent"), width="stretch"
        )

with tab_trend:
    trend_range = st.segmented_control(
        "期間", options=list(TREND_LABELS), format_func=TREND_LABELS.get,
        default="6", required=True, key="trend_range", label_visibility="collapsed",
    )
    # カテゴリの絞り込み(明細の検索バー)は、この後で描画されるため session_state から読む
    trend_categories = st.session_state.get("filter_categories") or []
    with open_db() as conn:
        trend = reports.monthly_trend(conn, trend_range, trend_categories)
    trend_df = pd.DataFrame({
        "年月": [analytics.month_label(p.month.first_day) for p in trend.points],
        "金額": [p.total for p in trend.points],
        "金額表示": [yen(p.total) for p in trend.points],
        "表示中の月": [p.month == current_month for p in trend.points],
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
    if trend.budget_line is not None:
        budget_df = pd.DataFrame({"予算": [trend.budget_line], "予算表示": [yen(trend.budget_line)]})
        trend_chart = bars + alt.Chart(budget_df).mark_rule(
            color="#E5484D", strokeDash=[6, 4], size=2
        ).encode(y="予算:Q", tooltip=[alt.Tooltip("予算表示:N", title="全体予算")])
        notes.append(f"赤い破線: 全体予算 {yen(trend.budget_line)}")
    elif trend.total_budget is not None:
        notes.append("カテゴリで絞り込み中のため、全体予算の線は表示していません")
    st.altair_chart(
        trend_chart.properties(height=320, background="transparent"), width="stretch"
    )
    st.caption(" / ".join(notes))

with col_chart, st.container(key="card-budget"):
    with st.container(horizontal=True, vertical_alignment="center",
                      horizontal_alignment="distribute", key="budget-header"):
        st.markdown(assets.render("card_title.html", title="予算"), unsafe_allow_html=True)
        if st.button("予算を設定", key="open_budget", icon=":material/tune:", type="tertiary"):
            budget_dialog(categories, budget_settings)
    if not budget_overview.categories:
        st.caption("カテゴリ別の予算は未設定です。「予算を設定」から設定できます。")
    for item in budget_overview.categories:
        st.markdown(budget_row_html(item.category_name, item.status), unsafe_allow_html=True)

with col_table, st.container(key="card-table"):
    st.markdown(assets.render("card_title.html", title="明細"), unsafe_allow_html=True)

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

    expense_filter = ExpenseFilter(
        start=start, end=end, category_ids=tuple(category_ids), keyword=keyword.strip()
    )
    with open_db() as conn:
        expenses = expense_service.list_expenses(conn, expense_filter)
        found = expense_service.summarize_expenses(conn, expense_filter)

    table_df = pd.DataFrame(
        {
            "日付": pd.to_datetime([e.date for e in expenses]),
            "カテゴリ": [[e.category_name] for e in expenses],
            "メモ": [e.memo for e in expenses],
            "金額": pd.Series([e.amount for e in expenses], dtype="int64"),
        }
    )
    # 選択は支出 ID(selected_ids)で持ち、表の位置ベースの状態は key で作り直す
    # (詳しくは kakeibo.selection)
    visible_ids = [e.id for e in expenses]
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
            f"{found.count}件 / 合計 {yen(found.total)}"
            + ("" if expenses else " ― 条件に合う明細はありません")
            + ("" if not expenses or selected_ids else " ― 行を選択して編集・削除できます"),
            width="stretch",
        )
        if st.button("編集", key="open_edit", icon=":material/edit:", width="content",
                     disabled=len(selected_ids) != 1, help="1件だけ選択すると編集できます"):
            edit_dialog(next(e for e in expenses if e.id == selected_ids[0]), categories)
        delete_label = f"削除({len(selected_ids)}件)" if selected_ids else "削除…"
        if st.button(delete_label, key="open_delete", icon=":material/delete:",
                     width="content", disabled=not expenses):
            delete_dialog(expenses, selected_ids)

with col_table, st.container(key="card-csv"):
    st.markdown(assets.render("card_title.html", title="CSV"), unsafe_allow_html=True)
    col_export, col_import = st.columns(2, gap="medium")
    with col_export:
        scope_labels = {"filtered": f"表示中の明細({len(expenses)}件)", "all": f"全件({all_count}件)"}
        scope = st.radio(
            "書き出す範囲", options=list(scope_labels), format_func=scope_labels.get,
            key="export_scope", horizontal=True,
        )
        with open_db() as conn:  # 日付の古い順の CSV
            export_data = csv_service.export_csv(
                conn, None if scope == "all" else expense_filter
            )
        st.download_button(
            "CSVをダウンロード",
            data=export_data,
            file_name=f"kakeibo_{scope}_{date.today():%Y%m%d}.csv",
            mime="text/csv", key="export_csv", icon=":material/download:", on_click="ignore",
        )
    with col_import:
        st.caption("CSV から支出をまとめて登録します。取り込む前に内容を確認できます。")
        if st.button("CSVを取り込む…", key="open_import", icon=":material/upload:"):
            import_dialog(categories)
