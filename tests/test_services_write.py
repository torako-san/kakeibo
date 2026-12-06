"""書き込み系のサービス層(登録・編集・削除・予算保存・CSV の書き出しと取り込み)のテスト。"""
from datetime import date

import pytest

from kakeibo import budget, csv_io, db
from kakeibo.errors import NotFoundError, StorageError, ValidationError
from kakeibo.schemas import BudgetIn, ExpenseFilter, ExpenseIn, ExpenseOut, YearMonth
from kakeibo.services import budgets, csv_files, expenses

FOOD, TRANSPORT, FUN = 1, 3, 7  # 食費・交通費・娯楽
DEC = YearMonth(2026, 12)


@pytest.fixture
def conn(tmp_path):
    # トリガーで失敗を起こすテストがあるので、ファイルの DB を使う
    c = db.connect(tmp_path / "w.db")
    db.init_db(c)
    yield c
    c.close()


def rows(conn):
    return [(r["date"], r["amount"], r["category_id"], r["memo"]) for r in db.list_expenses(conn)]


def fail_on(conn, table, event, when):
    """テスト用: 条件に合う書き込みを失敗させるトリガー。"""
    conn.execute(
        f"CREATE TRIGGER fail_{table}_{event} BEFORE {event} ON {table} "
        f"WHEN {when} BEGIN SELECT RAISE(ABORT, 'テスト用の失敗'); END"
    )
    conn.commit()


# ---- 登録 ----

def test_create_expense(conn):
    out = expenses.create_expense(conn, ExpenseIn(date(2026, 12, 3), 1200, FOOD, "ランチ"))
    assert out == ExpenseOut(out.id, date(2026, 12, 3), 1200, FOOD, "食費", "ランチ")
    assert expenses.list_expenses(conn) == [out]


@pytest.mark.parametrize("raw", ["１２３４", "￥1,234", "¥1,234円", " 1234 ", 1234])
def test_create_expense_normalizes_amount(conn, raw):
    out = expenses.create_expense(conn, ExpenseIn(date(2026, 12, 3), raw, FOOD))
    assert out.amount == 1234 and out.memo == ""


def test_create_expense_accepts_iso_date_string(conn):
    out = expenses.create_expense(conn, ExpenseIn("2026-12-03", 100, FOOD))
    assert out.date == date(2026, 12, 3)


@pytest.mark.parametrize("raw, reason", [
    ("", "入力"), ("abc", "数字"), ("1.5", "小数"), ("0", "1円以上"), ("ー100", "マイナス"),
    (None, "入力"), (0, "1円以上"), (True, "数字"),
])
def test_create_expense_invalid_amount(conn, raw, reason):
    with pytest.raises(ValidationError) as info:
        expenses.create_expense(conn, ExpenseIn(date(2026, 12, 3), raw, FOOD))
    assert list(info.value.errors) == ["amount"]
    assert reason in info.value.errors["amount"]
    assert rows(conn) == []


def test_create_expense_collects_all_errors(conn):
    """複数の項目のエラーを、まとめて1つの ValidationError で返す(項目の順は date, amount, category_id)。"""
    with pytest.raises(ValidationError) as info:
        expenses.create_expense(conn, ExpenseIn("2026-02-30", "abc", 999, 5))
    assert list(info.value.errors) == ["date", "amount", "category_id", "memo"]
    assert "YYYY-MM-DD" in info.value.errors["date"]
    assert "存在しないカテゴリ" in info.value.errors["category_id"]
    assert rows(conn) == []


def test_create_expense_storage_error(conn):
    fail_on(conn, "expenses", "INSERT", "1")
    with pytest.raises(StorageError):
        expenses.create_expense(conn, ExpenseIn(date(2026, 12, 3), 100, FOOD))
    assert rows(conn) == []


# ---- 編集 ----

@pytest.fixture
def two(conn):
    a = db.add_expense(conn, "2026-12-01", 500, TRANSPORT, "電車")
    b = db.add_expense(conn, "2026-12-02", 900, FOOD, "昼")
    return a, b


def test_update_expense(conn, two):
    a, b = two
    out = expenses.update_expense(conn, a, ExpenseIn(date(2026, 11, 30), "１，２３４", FUN, "映画"))
    assert out == ExpenseOut(a, date(2026, 11, 30), 1234, FUN, "娯楽", "映画")
    assert ("2026-11-30", 1234, FUN, "映画") in rows(conn)
    assert ("2026-12-02", 900, FOOD, "昼") in rows(conn)  # 他は変わらない


def test_update_expense_not_found(conn, two):
    with pytest.raises(NotFoundError) as info:
        expenses.update_expense(conn, 999, ExpenseIn(date(2026, 12, 1), 100, FOOD))
    assert (info.value.resource, info.value.key) == ("expense", 999)


def test_update_expense_validation_comes_before_not_found(conn, two):
    """不正な入力なら、対象の有無より先に ValidationError(これまでの画面と同じ順)。"""
    with pytest.raises(ValidationError):
        expenses.update_expense(conn, 999, ExpenseIn(date(2026, 12, 1), "0", FOOD))


def test_update_expense_invalid_keeps_original(conn, two):
    a, _ = two
    with pytest.raises(ValidationError) as info:
        expenses.update_expense(conn, a, ExpenseIn(date(2026, 12, 1), "ー5", 999))
    assert set(info.value.errors) == {"amount", "category_id"}
    assert ("2026-12-01", 500, TRANSPORT, "電車") in rows(conn)


def test_get_expense(conn, two):
    a, _ = two
    assert expenses.get_expense(conn, a).memo == "電車"
    with pytest.raises(NotFoundError):
        expenses.get_expense(conn, 999)


# ---- 削除 ----

def test_delete_expenses(conn, two):
    a, b = two
    assert expenses.delete_expenses(conn, [a, b]) == 2
    assert rows(conn) == []


def test_delete_expenses_ignores_missing_ids(conn, two):
    """存在しない ID は数えない(これまでの画面と同じ。エラーにはしない)。"""
    a, _ = two
    assert expenses.delete_expenses(conn, [a, 999, a]) == 1
    assert [r[3] for r in rows(conn)] == ["昼"]


def test_delete_expenses_empty(conn, two):
    assert expenses.delete_expenses(conn, []) == 0
    assert len(rows(conn)) == 2


def test_delete_expenses_rolls_back(conn, two):
    """途中で失敗したら、1件も削除しない。"""
    a, b = two
    fail_on(conn, "expenses", "DELETE", f"OLD.id = {b}")
    with pytest.raises(StorageError):
        expenses.delete_expenses(conn, [a, b])
    assert len(rows(conn)) == 2


# ---- 予算の保存 ----

def stored_budgets(conn):
    return ({b["category_id"]: b["amount"] for b in db.list_category_budgets(conn)},
            db.get_total_budget(conn))


def test_save_budgets(conn):
    db.add_expense(conn, "2026-12-01", 900, FOOD, "")
    result = budgets.save_budgets(
        conn, BudgetIn(total="￥５０，０００", categories={FOOD: "1000", TRANSPORT: "", FUN: 2000}),
        month=DEC,
    )
    assert stored_budgets(conn) == ({FOOD: 1000, FUN: 2000}, 50000)
    # 保存後の状態を返す
    assert result.month == DEC
    assert result.total.budget == 50000 and result.total.spent == 900
    assert [(c.category_id, c.status.budget, c.status.level) for c in result.categories] == [
        (FOOD, 1000, budget.Level.WARNING), (FUN, 2000, budget.Level.OK),
    ]


def test_save_budgets_blank_deletes(conn):
    db.save_budgets(conn, total=100, category_amounts={FOOD: 300})
    budgets.save_budgets(conn, BudgetIn(total="  ", categories={FOOD: None}), month=DEC)
    assert stored_budgets(conn) == ({}, None)


def test_save_budgets_leaves_unlisted_categories(conn):
    db.save_budgets(conn, total=None, category_amounts={FOOD: 300, FUN: 700})
    budgets.save_budgets(conn, BudgetIn(total=None, categories={FOOD: 400}), month=DEC)
    assert stored_budgets(conn) == ({FOOD: 400, FUN: 700}, None)


def test_save_budgets_collects_all_errors_and_saves_nothing(conn):
    db.save_budgets(conn, total=100, category_amounts={FOOD: 300})
    with pytest.raises(ValidationError) as info:
        budgets.save_budgets(
            conn, BudgetIn(total="0", categories={FOOD: "500", TRANSPORT: "ー1", FUN: "1.5", 999: "10"}),
            month=DEC,
        )
    assert info.value.errors == {
        "total": "金額は1円以上で入力してください",
        budgets.category_field(TRANSPORT): "マイナスの金額は入力できません",
        budgets.category_field(FUN): "小数は入力できません(1円単位の整数で入力してください)",
        budgets.category_field(999): "存在しないカテゴリです: 999",
    }
    assert stored_budgets(conn) == ({FOOD: 300}, 100)


def test_category_field_name():
    assert budgets.category_field(7) == "categories.7"
    assert budgets.TOTAL_FIELD == "total"


def test_save_budgets_rolls_back_on_storage_error(conn):
    db.save_budgets(conn, total=100, category_amounts={FOOD: 300})
    fail_on(conn, "category_budgets", "INSERT", f"NEW.category_id = {FUN}")
    with pytest.raises(StorageError):
        budgets.save_budgets(
            conn, BudgetIn(total=500, categories={FOOD: None, TRANSPORT: 600, FUN: 2000}), month=DEC
        )
    assert stored_budgets(conn) == ({FOOD: 300}, 100)


# ---- CSV の書き出し ----

@pytest.fixture
def three(conn):
    db.add_expense(conn, "2026-12-02", 500, TRANSPORT, "=1+1")
    db.add_expense(conn, "2026-11-01", 1000, FOOD, "先月")
    db.add_expense(conn, "2026-12-01", 300, FOOD, "昼")


def test_export_csv_all_oldest_first(conn, three):
    data = csv_files.export_csv(conn)
    assert data.startswith(b"\xef\xbb\xbf")
    lines = data.decode("utf-8-sig").splitlines()
    assert lines == ["日付,金額,カテゴリ,メモ", "2026-11-01,1000,食費,先月",
                     "2026-12-01,300,食費,昼", "2026-12-02,500,交通費,'=1+1"]


def test_export_csv_filtered(conn, three):
    data = csv_files.export_csv(conn, ExpenseFilter(start=date(2026, 12, 1), category_ids=(FOOD,)))
    assert data.decode("utf-8-sig").splitlines()[1:] == ["2026-12-01,300,食費,昼"]


def test_export_csv_matches_csv_io(conn, three):
    assert csv_files.export_csv(conn) == csv_io.export_csv(reversed(db.list_expenses(conn)))


def test_export_csv_invalid_filter(conn):
    with pytest.raises(ValidationError):
        csv_files.export_csv(conn, ExpenseFilter(start=date(2026, 12, 2), end=date(2026, 12, 1)))


def test_export_then_import_round_trip(conn, three):
    data = csv_files.export_csv(conn)
    preview = csv_files.preview_import(conn, data)
    assert (preview.valid_count, preview.duplicate_count, preview.new_count) == (3, 3, 0)


# ---- CSV の取り込み ----

CSV_OK = (
    "日付,金額,カテゴリ,メモ\n"
    "2026/11/03,\"¥1,200\",食費,取り込み1\n"
    "2026-11-04,３００,交通費,取り込み2\n"
).encode("utf-8")


def test_preview_import(conn):
    p = csv_files.preview_import(conn, CSV_OK)
    assert (p.encoding, p.valid_count, p.new_count, p.duplicate_count) == ("UTF-8", 2, 2, 0)
    assert p.errors == () and p.can_import
    assert [(r.line, r.date, r.amount, r.category_id, r.category_name, r.memo, r.duplicate)
            for r in p.head] == [
        (2, date(2026, 11, 3), 1200, FOOD, "食費", "取り込み1", False),
        (3, date(2026, 11, 4), 300, TRANSPORT, "交通費", "取り込み2", False),
    ]
    assert rows(conn) == []  # DB は変更しない
    p.to_dict()


def test_preview_import_head_is_limited(conn):
    body = "".join(f"2026-11-{d:02d},{d},食費,m{d}\n" for d in range(1, 11))
    p = csv_files.preview_import(conn, ("日付,金額,カテゴリ,メモ\n" + body).encode())
    assert p.valid_count == 10 and len(p.head) == 5
    assert len(csv_files.preview_import(conn, ("日付,金額,カテゴリ,メモ\n" + body).encode(), head=3).head) == 3


def test_preview_import_with_errors_and_duplicates(conn):
    db.add_expense(conn, "2026-11-03", 1200, FOOD, "取り込み1")
    data = CSV_OK + "2026/02/30,100,食費,\n2026-11-05,0,外食,\n".encode()
    p = csv_files.preview_import(conn, data)
    assert (p.valid_count, p.duplicate_count, p.new_count) == (2, 1, 1)
    assert [(e.line, len(e.reasons)) for e in p.errors] == [(4, 1), (5, 2)]
    assert "外食" in p.errors[1].message and "金額" in p.errors[1].message
    assert not p.can_import
    assert [r.duplicate for r in p.head] == [True, False]
    assert p.count_to_import(include_duplicates=False) == 1
    assert p.count_to_import(include_duplicates=True) == 2


def test_preview_import_shift_jis(conn):
    p = csv_files.preview_import(conn, CSV_OK.decode().replace("¥", "￥").encode("cp932"))
    assert p.encoding == "Shift_JIS" and p.valid_count == 2


@pytest.mark.parametrize("data, word", [
    ("日付,金額,メモ\n2026-11-01,100,x\n".encode(), "カテゴリ"),
    (b"\x82", "文字コード"),  # UTF-8 でも Shift_JIS でも読めない
    (b"", "空"),
    (("日付,金額,カテゴリ,メモ\n" + "#" * csv_io.MAX_BYTES).encode(), "5MB"),
])
def test_preview_import_file_errors(conn, data, word):
    """ファイル全体の問題は、項目 "file" の ValidationError。"""
    with pytest.raises(ValidationError) as info:
        csv_files.preview_import(conn, data)
    assert list(info.value.errors) == ["file"] and word in info.value.errors["file"]


def test_import_csv(conn):
    result = csv_files.import_csv(conn, CSV_OK, include_duplicates=False)
    assert (result.added, result.skipped_duplicates) == (2, 0)
    assert sorted(rows(conn)) == [("2026-11-03", 1200, FOOD, "取り込み1"),
                                  ("2026-11-04", 300, TRANSPORT, "取り込み2")]


def test_import_csv_skips_or_includes_duplicates(conn):
    db.add_expense(conn, "2026-11-03", 1200, FOOD, "取り込み1")
    r = csv_files.import_csv(conn, CSV_OK, include_duplicates=False)
    assert (r.added, r.skipped_duplicates) == (1, 1)
    r = csv_files.import_csv(conn, CSV_OK, include_duplicates=True)
    assert (r.added, r.skipped_duplicates) == (2, 0)
    assert [x[3] for x in rows(conn)].count("取り込み1") == 2  # 既存1 + 重複込みの2回目で1


def test_import_csv_rejudges_duplicates_at_execution(conn):
    """プレビューのあとで同じ支出が登録されたら、実行時に重複として扱う。"""
    preview = csv_files.preview_import(conn, CSV_OK)
    assert preview.new_count == 2
    db.add_expense(conn, "2026-11-04", 300, TRANSPORT, "取り込み2")  # 別の操作で登録された
    r = csv_files.import_csv(conn, CSV_OK, include_duplicates=False)
    assert (r.added, r.skipped_duplicates) == (1, 1)
    assert [x[3] for x in rows(conn)].count("取り込み2") == 1


def test_import_csv_revalidates_at_execution(conn):
    """プレビューのあとでカテゴリが消えたら、実行時にエラー行として取り込まない。"""
    assert csv_files.preview_import(conn, CSV_OK).can_import
    with conn:
        conn.execute("DELETE FROM categories WHERE id = ?", (TRANSPORT,))
    with pytest.raises(ValidationError) as info:
        csv_files.import_csv(conn, CSV_OK, include_duplicates=False)
    assert list(info.value.errors) == ["rows"] and "3行目" in info.value.errors["rows"]
    assert rows(conn) == []


def test_import_csv_with_error_rows_imports_nothing(conn):
    data = CSV_OK + "2026/02/30,100,食費,\n".encode()
    with pytest.raises(ValidationError) as info:
        csv_files.import_csv(conn, data, include_duplicates=True)
    assert "rows" in info.value.errors
    assert rows(conn) == []


def test_import_csv_file_error(conn):
    with pytest.raises(ValidationError) as info:
        csv_files.import_csv(conn, b"", include_duplicates=False)
    assert list(info.value.errors) == ["file"]


def test_import_csv_rolls_back(conn):
    fail_on(conn, "expenses", "INSERT", "NEW.memo = '取り込み2'")
    with pytest.raises(StorageError):
        csv_files.import_csv(conn, CSV_OK, include_duplicates=False)
    assert rows(conn) == []  # 1件目も入っていない


def test_import_csv_only_duplicates_adds_nothing(conn):
    csv_files.import_csv(conn, CSV_OK, include_duplicates=False)
    r = csv_files.import_csv(conn, CSV_OK, include_duplicates=False)
    assert (r.added, r.skipped_duplicates) == (0, 2)
    assert len(rows(conn)) == 2


def test_storage_error_is_kakeibo_error():
    from kakeibo.errors import KakeiboError
    assert issubclass(StorageError, KakeiboError)
