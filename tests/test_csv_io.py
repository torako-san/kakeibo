import csv
import io
from datetime import date

import pytest

from kakeibo import csv_io
from kakeibo.csv_io import CsvError

CATEGORIES = {"食費": 1, "日用品": 2, "交通費": 3, "娯楽": 7}
BOM = b"\xef\xbb\xbf"


def expense(d, amount, name, memo="", cid=None):
    return {"date": d, "amount": amount, "category_name": name,
            "category_id": cid or CATEGORIES[name], "memo": memo}


def read_back(data: bytes) -> list[list[str]]:
    return list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))


def parse(text: str, encoding="utf-8"):
    return csv_io.parse_csv(text.encode(encoding), CATEGORIES)


# ---- エクスポート ----

def test_export_columns_bom_and_format():
    data = csv_io.export_csv([
        expense("2026-12-01", 1200, "食費", "ランチ"),
        expense("2026-12-03", 300, "交通費"),
    ])
    assert data.startswith(BOM)  # Excel で文字化けしない UTF-8(BOM 付き)
    assert b"\r\n" in data
    assert read_back(data) == [
        ["日付", "金額", "カテゴリ", "メモ"],
        ["2026-12-01", "1200", "食費", "ランチ"],
        ["2026-12-03", "300", "交通費", ""],
    ]


def test_export_empty_has_header_only():
    assert read_back(csv_io.export_csv([])) == [["日付", "金額", "カテゴリ", "メモ"]]


@pytest.mark.parametrize(
    "memo, expected",
    [
        ("=SUM(A1:A9)", "'=SUM(A1:A9)"),
        ("+81-90-0000", "'+81-90-0000"),
        ("-1+2", "'-1+2"),
        ("@cmd", "'@cmd"),
        ("\t=1", "'\t=1"),
        ("ランチ=1000円", "ランチ=1000円"),   # 先頭以外は対象外
        ("'quoted", "'quoted"),
        ("", ""),
    ],
)
def test_export_escapes_formula_cells(memo, expected):
    rows = read_back(csv_io.export_csv([expense("2026-12-01", 100, "食費", memo)]))
    assert rows[1][3] == expected


def test_export_keeps_commas_quotes_newlines():
    memo = 'a,b "c"\n2行目'
    rows = read_back(csv_io.export_csv([expense("2026-12-01", 100, "食費", memo)]))
    assert rows[1][3] == memo


# ---- 文字コード ----

SAMPLE = "日付,金額,カテゴリ,メモ\n2026-12-01,1200,食費,ランチ\n"


@pytest.mark.parametrize(
    "data, encoding",
    [
        (BOM + SAMPLE.encode("utf-8"), "UTF-8(BOM付き)"),
        (SAMPLE.encode("utf-8"), "UTF-8"),
        (SAMPLE.encode("cp932"), "Shift_JIS"),
    ],
)
def test_decode_detects_encoding(data, encoding):
    text, detected = csv_io.decode_csv(data)
    assert detected == encoding
    assert text == SAMPLE


def test_parse_cp932_file():
    result = parse(SAMPLE + "2026/12/2,500,交通費,ＪＲ線\n", encoding="cp932")
    assert result.encoding == "Shift_JIS"
    assert [(r.category_name, r.memo) for r in result.rows] == [("食費", "ランチ"), ("交通費", "ＪＲ線")]


def test_decode_rejects_unknown_encoding():
    # UTF-8 としても cp932 としても読めないバイト列
    with pytest.raises(CsvError, match="文字コード"):
        csv_io.decode_csv(b"\x80\x81\xff\xfe\xfd")


# ---- 解析(正常系) ----

def test_parse_valid_rows():
    result = parse(
        "日付,金額,カテゴリ,メモ\n"
        "2026-12-01,1200,食費,ランチ\n"
        "2026/12/02,\"¥1,500\",娯楽,映画\n"
        "2026/1/5,３００円,交通費,\n"
    )
    assert result.errors == []
    assert [(r.line, r.expense_date, r.amount, r.category_id, r.memo) for r in result.rows] == [
        (2, date(2026, 12, 1), 1200, 1, "ランチ"),
        (3, date(2026, 12, 2), 1500, 7, "映画"),
        (4, date(2026, 1, 5), 300, 3, ""),
    ]


def test_parse_memo_column_optional_and_column_order_free():
    result = parse("カテゴリ,金額,日付,備考\n食費,100,2026-12-01,無視される列\n")
    assert result.errors == []
    assert [(r.amount, r.memo) for r in result.rows] == [(100, "")]


def test_parse_skips_blank_lines_and_trims_header():
    result = parse(" 日付 ,金額, カテゴリ,メモ\n\n2026-12-01,100,食費,a\n,,,\n")
    assert len(result.rows) == 1 and result.errors == []


def test_parse_header_only():
    result = parse("日付,金額,カテゴリ,メモ\n")
    assert result.rows == [] and result.errors == []


@pytest.mark.parametrize("missing", ["日付", "金額", "カテゴリ"])
def test_parse_missing_required_column(missing):
    header = ",".join(c for c in ["日付", "金額", "カテゴリ", "メモ"] if c != missing)
    with pytest.raises(CsvError, match=missing):
        parse(header + "\n")


def test_parse_empty_file():
    with pytest.raises(CsvError, match="空"):
        csv_io.parse_csv(b"", CATEGORIES)


def test_parse_duplicate_header():
    with pytest.raises(CsvError, match="重複"):
        parse("日付,金額,カテゴリ,金額\n")


# ---- 解析(エラー行) ----

def errors_by_line(result):
    return {e.line: e.message for e in result.errors}


@pytest.mark.parametrize(
    "value, ok",
    [
        ("2026-12-01", True), ("2026/12/01", True), ("2026/1/5", True), (" 2026/1/5 ", True),
        ("2026-1-5", False), ("2026.12.01", False), ("12/01/2026", False),
        ("20261201", False), ("2026/02/30", False), ("2026-13-01", False), ("", False),
    ],
)
def test_parse_date_formats(value, ok):
    result = parse(f"日付,金額,カテゴリ\n{value},100,食費\n")
    if ok:
        assert result.errors == []
    else:
        assert result.rows == []
        assert "日付" in errors_by_line(result)[2]


@pytest.mark.parametrize(
    "value, reason",
    [("0", "1円以上"), ("abc", "数字"), ("1.5", "小数"), ("-100", "マイナス"),
     ("ー100", "マイナス"), ("", "入力")],
)
def test_parse_invalid_amount(value, reason):
    result = parse(f"日付,金額,カテゴリ\n2026-12-01,{value},食費\n")
    assert result.rows == []
    message = errors_by_line(result)[2]
    assert "金額" in message and reason in message


@pytest.mark.parametrize("name", ["外食", "食 費", "しょくひ", ""])
def test_parse_unknown_category(name):
    result = parse(f"日付,金額,カテゴリ\n2026-12-01,100,{name}\n")
    assert result.rows == []
    assert "カテゴリ" in errors_by_line(result)[2]


def test_parse_category_ignores_surrounding_spaces():
    assert parse("日付,金額,カテゴリ\n2026-12-01,100, 食費 \n").rows[0].category_id == 1


def test_parse_collects_all_reasons_and_line_numbers():
    result = parse(
        "日付,金額,カテゴリ,メモ\n"
        "2026-12-01,100,食費,\"複数行の\nメモ\"\n"   # 2〜3行目(1件)
        "2026/13/1,0,外食,x\n"                       # 4行目: 3つのエラー
        "2026-12-02,200,食費,ok\n"
        "2026-12-03,abc,娯楽\n"                      # 6行目
    )
    errors = errors_by_line(result)
    assert set(errors) == {4, 6}
    assert all(k in errors[4] for k in ("日付", "金額", "カテゴリ"))
    assert [r.memo for r in result.rows] == ["複数行の\nメモ", "ok"]


# ---- サイズ上限 ----

def test_size_limit():
    header = "日付,金額,カテゴリ,メモ\n".encode()
    padding = b"#" * (csv_io.MAX_BYTES - len(header))
    csv_io.decode_csv(header + padding)  # ちょうど上限は OK
    with pytest.raises(CsvError, match="5MB"):
        csv_io.parse_csv(header + padding + b"#", CATEGORIES)


def test_row_limit():
    row = "2026-12-01,100,食費,\n"
    ok = "日付,金額,カテゴリ,メモ\n" + row * csv_io.MAX_ROWS
    assert len(parse(ok).rows) == csv_io.MAX_ROWS
    with pytest.raises(CsvError, match="10,000"):
        parse(ok + row)


# ---- 重複 ----

def test_plan_marks_duplicates_against_existing():
    result = parse(
        "日付,金額,カテゴリ,メモ\n"
        "2026-12-01,1200,食費,ランチ\n"     # 既存と同じ → 重複
        "2026-12-01,1200,食費,ランチ2\n"    # メモが違う → 新規
        "2026-12-02,300,交通費,\n"          # 既存1件に対してファイルに2件 → 1件重複・1件新規
        "2026-12-02,300,交通費,\n"
    )
    existing = [expense("2026-12-01", 1200, "食費", "ランチ"), expense("2026-12-02", 300, "交通費")]
    plan = csv_io.build_plan(result, existing)
    assert [r.line for r in plan.new] == [3, 5]
    assert [r.line for r in plan.duplicates] == [2, 4]
    assert [r.line for r in plan.rows_to_import(include_duplicates=False)] == [3, 5]
    assert [r.line for r in plan.rows_to_import(include_duplicates=True)] == [2, 3, 4, 5]
    assert plan.can_import


def test_plan_with_errors_cannot_import():
    plan = csv_io.build_plan(parse("日付,金額,カテゴリ\n2026-12-01,100,食費\nx,0,外食\n"), [])
    assert not plan.can_import
    assert len(plan.new) == 1 and len(plan.errors) == 1


def test_plan_with_nothing_to_import():
    plan = csv_io.build_plan(parse("日付,金額,カテゴリ\n"), [])
    assert not plan.can_import


# ---- 往復(エクスポート → インポート) ----

def test_round_trip_restores_escaped_memo():
    original = [
        expense("2026-12-01", 1200, "食費", "=SUM(A1)"),
        expense("2026-12-02", 300, "交通費", "-片道"),
        expense("2026-12-03", 500, "娯楽", 'a,"b"\nc'),
    ]
    result = csv_io.parse_csv(csv_io.export_csv(original), CATEGORIES)
    assert result.errors == []
    assert [(r.expense_date.isoformat(), r.amount, r.category_name, r.memo) for r in result.rows] == [
        (e["date"], e["amount"], e["category_name"], e["memo"]) for e in original
    ]
    # 書き出したものをそのまま取り込むと、すべて重複になる
    assert csv_io.build_plan(result, original).new == []
