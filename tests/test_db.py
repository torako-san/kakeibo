import sqlite3
from datetime import date

import pytest

from kakeibo import db

DEFAULT_CATEGORIES = [
    "食費", "日用品", "交通費", "住居", "光熱費",
    "通信費", "娯楽", "衣服", "医療", "その他",
]


@pytest.fixture
def conn():
    c = db.connect(":memory:")
    db.init_db(c)
    yield c
    c.close()


def category_id(conn, name):
    return next(c["id"] for c in db.list_categories(conn) if c["name"] == name)


# ---- 初期化・カテゴリ ----

def test_init_db_creates_default_categories(conn):
    names = [c["name"] for c in db.list_categories(conn)]
    assert names == DEFAULT_CATEGORIES


def test_init_db_is_idempotent(conn):
    db.init_db(conn)
    assert len(db.list_categories(conn)) == len(DEFAULT_CATEGORIES)


def test_connect_with_file(tmp_path):
    path = tmp_path / "test.db"
    c = db.connect(path)
    db.init_db(c)
    c.close()
    c = db.connect(path)
    assert len(db.list_categories(c)) == len(DEFAULT_CATEGORIES)
    c.close()


# ---- 追加・一覧 ----

def test_add_and_list_expense(conn):
    food = category_id(conn, "食費")
    expense_id = db.add_expense(conn, date(2026, 12, 1), 1200, food, "ランチ")

    rows = db.list_expenses(conn)
    assert len(rows) == 1
    row = rows[0]
    assert row["id"] == expense_id
    assert row["date"] == "2026-12-01"
    assert row["amount"] == 1200
    assert isinstance(row["amount"], int)
    assert row["category_id"] == food
    assert row["category_name"] == "食費"
    assert row["memo"] == "ランチ"


def test_add_expense_accepts_iso_string_date_and_empty_memo(conn):
    db.add_expense(conn, "2026-12-02", 500, category_id(conn, "交通費"))
    row = db.list_expenses(conn)[0]
    assert row["date"] == "2026-12-02"
    assert row["memo"] == ""


def test_list_expenses_ordered_newest_first(conn):
    cid = category_id(conn, "食費")
    db.add_expense(conn, "2026-11-01", 100, cid)
    db.add_expense(conn, "2026-12-01", 200, cid)
    db.add_expense(conn, "2026-11-15", 300, cid)
    assert [r["date"] for r in db.list_expenses(conn)] == [
        "2026-12-01", "2026-11-15", "2026-11-01",
    ]


def test_list_expenses_with_period_is_inclusive(conn):
    cid = category_id(conn, "食費")
    for d in ["2026-10-31", "2026-11-01", "2026-11-15", "2026-11-30", "2026-12-01"]:
        db.add_expense(conn, d, 100, cid)

    rows = db.list_expenses(conn, start=date(2026, 11, 1), end=date(2026, 11, 30))
    assert sorted(r["date"] for r in rows) == ["2026-11-01", "2026-11-15", "2026-11-30"]

    assert len(db.list_expenses(conn, start="2026-11-30")) == 2
    assert len(db.list_expenses(conn, end="2026-11-01")) == 2


# ---- 更新・削除 ----

def test_update_expense(conn):
    expense_id = db.add_expense(conn, "2026-12-01", 1000, category_id(conn, "食費"), "旧")
    other = category_id(conn, "娯楽")

    assert db.update_expense(conn, expense_id, "2026-12-03", 3000, other, "新") is True

    row = db.list_expenses(conn)[0]
    assert (row["date"], row["amount"], row["category_name"], row["memo"]) == (
        "2026-12-03", 3000, "娯楽", "新",
    )


def test_update_nonexistent_expense_returns_false(conn):
    assert db.update_expense(conn, 999, "2026-12-01", 100, category_id(conn, "食費")) is False


def test_delete_expense(conn):
    cid = category_id(conn, "食費")
    keep = db.add_expense(conn, "2026-12-01", 100, cid)
    remove = db.add_expense(conn, "2026-12-02", 200, cid)

    assert db.delete_expense(conn, remove) is True
    assert [r["id"] for r in db.list_expenses(conn)] == [keep]


def test_delete_nonexistent_expense_returns_false(conn):
    assert db.delete_expense(conn, 999) is False


# ---- 異常系 ----

@pytest.mark.parametrize("amount", [0, -1, -1000])
def test_add_expense_rejects_non_positive_amount(conn, amount):
    with pytest.raises(ValueError):
        db.add_expense(conn, "2026-12-01", amount, category_id(conn, "食費"))
    assert db.list_expenses(conn) == []


@pytest.mark.parametrize("amount", [100.0, 1.5, "100", True, None])
def test_add_expense_rejects_non_int_amount(conn, amount):
    with pytest.raises(ValueError):
        db.add_expense(conn, "2026-12-01", amount, category_id(conn, "食費"))


def test_add_expense_rejects_unknown_category(conn):
    with pytest.raises(ValueError):
        db.add_expense(conn, "2026-12-01", 100, 9999)
    assert db.list_expenses(conn) == []


@pytest.mark.parametrize("bad_date", ["2026-13-01", "2026/12/01", "", None])
def test_add_expense_rejects_invalid_date(conn, bad_date):
    with pytest.raises(ValueError):
        db.add_expense(conn, bad_date, 100, category_id(conn, "食費"))


@pytest.mark.parametrize("amount", [0, -500])
def test_update_expense_rejects_non_positive_amount(conn, amount):
    cid = category_id(conn, "食費")
    expense_id = db.add_expense(conn, "2026-12-01", 100, cid)
    with pytest.raises(ValueError):
        db.update_expense(conn, expense_id, "2026-12-01", amount, cid)
    assert db.list_expenses(conn)[0]["amount"] == 100


def test_update_expense_rejects_unknown_category(conn):
    cid = category_id(conn, "食費")
    expense_id = db.add_expense(conn, "2026-12-01", 100, cid)
    with pytest.raises(ValueError):
        db.update_expense(conn, expense_id, "2026-12-01", 100, 9999)
    assert db.list_expenses(conn)[0]["category_id"] == cid


def test_db_constraint_rejects_non_positive_amount_directly(conn):
    """アプリ層を経由しない書き込みも CHECK 制約で拒否される。"""
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO expenses (date, amount, category_id) VALUES (?, ?, ?)",
            ("2026-12-01", 0, category_id(conn, "食費")),
        )


def test_db_constraint_rejects_unknown_category_directly(conn):
    """外部キー制約が有効になっている。"""
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO expenses (date, amount, category_id) VALUES (?, ?, ?)",
            ("2026-12-01", 100, 9999),
        )


# ---- 絞り込み(カテゴリ・キーワード) ----

@pytest.fixture
def sample(conn):
    """絞り込み用のデータ。戻り値はカテゴリ名 → id。"""
    ids = {c["name"]: c["id"] for c in db.list_categories(conn)}
    rows = [
        ("2026-10-20", 800, "食費", "Lunch 弁当"),
        ("2026-11-03", 1200, "食費", "lunch with team"),
        ("2026-11-10", 300, "交通費", "電車"),
        ("2026-11-12", 5000, "娯楽", "映画 100%OFF?"),
        ("2026-11-20", 2000, "娯楽", "LUNCH_party"),
        ("2026-12-01", 400, "日用品", "洗剤"),
        ("2026-12-02", 150, "その他", "a_b"),
        ("2026-12-02", 160, "その他", "axb"),
    ]
    for d, amount, cat, memo in rows:
        db.add_expense(conn, d, amount, ids[cat], memo)
    return ids


def memos(rows):
    return sorted(r["memo"] for r in rows)


def test_filter_keyword_partial_match_case_insensitive(conn, sample):
    rows = db.list_expenses(conn, keyword="lunch")
    assert memos(rows) == ["LUNCH_party", "Lunch 弁当", "lunch with team"]


def test_filter_keyword_japanese_partial_match(conn, sample):
    assert memos(db.list_expenses(conn, keyword="弁")) == ["Lunch 弁当"]


def test_filter_keyword_percent_is_literal(conn, sample):
    assert memos(db.list_expenses(conn, keyword="100%")) == ["映画 100%OFF?"]
    assert memos(db.list_expenses(conn, keyword="%")) == ["映画 100%OFF?"]


def test_filter_keyword_underscore_is_literal(conn, sample):
    # エスケープしないと「_」が任意の1文字になり "axb" にも一致してしまう
    assert memos(db.list_expenses(conn, keyword="a_b")) == ["a_b"]
    assert memos(db.list_expenses(conn, keyword="_")) == ["LUNCH_party", "a_b"]


def test_filter_keyword_backslash_is_literal(conn):
    cid = category_id(conn, "その他")
    db.add_expense(conn, "2026-12-01", 100, cid, r"C:\temp")
    db.add_expense(conn, "2026-12-01", 100, cid, "C:temp")
    assert memos(db.list_expenses(conn, keyword="\\")) == [r"C:\temp"]


def test_filter_keyword_no_match(conn, sample):
    assert db.list_expenses(conn, keyword="存在しない語") == []


@pytest.mark.parametrize("keyword", [None, ""])
def test_filter_keyword_empty_means_no_filter(conn, sample, keyword):
    assert len(db.list_expenses(conn, keyword=keyword)) == 8


def test_filter_single_category(conn, sample):
    rows = db.list_expenses(conn, category_ids=[sample["交通費"]])
    assert memos(rows) == ["電車"]


def test_filter_multiple_categories_or(conn, sample):
    rows = db.list_expenses(conn, category_ids=[sample["食費"], sample["日用品"]])
    assert memos(rows) == ["Lunch 弁当", "lunch with team", "洗剤"]


def test_filter_category_no_match(conn, sample):
    assert db.list_expenses(conn, category_ids=[sample["医療"]]) == []


@pytest.mark.parametrize("category_ids", [None, []])
def test_filter_category_empty_means_no_filter(conn, sample, category_ids):
    assert len(db.list_expenses(conn, category_ids=category_ids)) == 8


def test_filter_combination_is_and(conn, sample):
    rows = db.list_expenses(
        conn,
        start="2026-11-01",
        end="2026-11-30",
        category_ids=[sample["食費"], sample["娯楽"]],
        keyword="LUNCH",
    )
    # 10月の「Lunch 弁当」は期間外、「映画」はキーワード不一致
    assert memos(rows) == ["LUNCH_party", "lunch with team"]


def test_filter_combination_no_match(conn, sample):
    rows = db.list_expenses(
        conn, start="2026-12-01", category_ids=[sample["食費"]], keyword="lunch"
    )
    assert rows == []


# ---- 集計 ----

def test_sum_by_category(conn, sample):
    assert db.sum_by_category(conn) == [
        ("娯楽", 7000),
        ("食費", 2000),
        ("日用品", 400),
        ("その他", 310),
        ("交通費", 300),
    ]


def test_sum_by_category_with_period(conn, sample):
    assert db.sum_by_category(conn, start="2026-11-01", end="2026-11-30") == [
        ("娯楽", 7000),
        ("食費", 1200),
        ("交通費", 300),
    ]


def test_sum_by_category_returns_int(conn, sample):
    assert all(isinstance(total, int) for _, total in db.sum_by_category(conn))


def test_sum_by_category_no_match(conn, sample):
    assert db.sum_by_category(conn, start="2027-01-01") == []


def test_sum_by_month(conn, sample):
    assert db.sum_by_month(conn) == [
        ("2026-10", 800),
        ("2026-11", 8500),
        ("2026-12", 710),
    ]


def test_sum_by_month_with_period(conn, sample):
    assert db.sum_by_month(conn, start="2026-11-15", end="2026-12-01") == [
        ("2026-11", 2000),
        ("2026-12", 400),
    ]


def test_sum_by_month_no_match(conn, sample):
    assert db.sum_by_month(conn, end="2026-01-01") == []


# ---- 件数・合計のサマリー ----

def test_summarize_all(conn, sample):
    assert db.summarize(conn) == {"total": 10010, "count": 8}


def test_summarize_with_filters(conn, sample):
    result = db.summarize(
        conn, start="2026-11-01", end="2026-11-30",
        category_ids=[sample["食費"], sample["娯楽"]], keyword="lunch",
    )
    assert result == {"total": 3200, "count": 2}


def test_summarize_no_match_is_zero(conn, sample):
    result = db.summarize(conn, start="2027-01-01")
    assert result == {"total": 0, "count": 0}
    assert isinstance(result["total"], int)
