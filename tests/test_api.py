"""API(kakeibo.api)の各エンドポイントのテスト。DB は一時ファイルを使う。"""
import logging

import pytest
from fastapi.testclient import TestClient

from api_helpers import (
    BASE_URL, FOOD, FUN, LAST_MONTH, THIS_MONTH, TRANSPORT, WRITE, add_trigger, seed, stored, ym,
)
from kakeibo import csv_io
from kakeibo.api.main import create_app


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "api.db"
    monkeypatch.setenv("KAKEIBO_DB", str(path))
    return path


@pytest.fixture
def ids(db_path):
    return seed(db_path)


@pytest.fixture
def client(db_path):
    # 500 の応答を確かめるため、サーバー側の例外をテストに投げ直さない
    with TestClient(create_app(), base_url=BASE_URL, raise_server_exceptions=False) as c:
        yield c


def assert_422(res, *fields):
    assert res.status_code == 422, res.text
    body = res.json()
    assert body["message"] and set(body["errors"]) == set(fields), body
    return body["errors"]


# ---- health・categories ----

def test_health(client):
    res = client.get("/api/health")
    assert res.status_code == 200 and res.json() == {"status": "ok"}


def test_startup_initializes_db(client, db_path):
    assert db_path.exists()


def test_categories(client):
    res = client.get("/api/categories")
    assert res.status_code == 200
    assert len(res.json()) == 10 and res.json()[0] == {"id": 1, "name": "食費"}


# ---- 支出の一覧 ----

def test_list_expenses(client, ids):
    body = client.get("/api/expenses").json()
    assert [e["memo"] for e in body["items"]] == ["映画 Lunch", "電車", "ランチ", "先月のランチ"]
    assert (body["total_count"], body["total_amount"], body["limit"], body["offset"]) == (4, 6500, None, 0)
    first = body["items"][0]
    assert first == {"id": ids["映画 Lunch"], "date": THIS_MONTH.replace(day=3).isoformat(),
                     "amount": 3000, "category_id": FUN, "category_name": "娯楽", "memo": "映画 Lunch"}


def test_list_expenses_filters(client, ids):
    start, end = THIS_MONTH.isoformat(), THIS_MONTH.replace(day=28).isoformat()
    body = client.get("/api/expenses", params={"start": start, "end": end}).json()
    assert [e["memo"] for e in body["items"]] == ["映画 Lunch", "電車", "ランチ"]
    body = client.get("/api/expenses", params={"category_ids": [FOOD, TRANSPORT]}).json()
    assert [e["memo"] for e in body["items"]] == ["電車", "ランチ", "先月のランチ"]
    body = client.get("/api/expenses", params={"keyword": "lunch"}).json()
    assert [e["memo"] for e in body["items"]] == ["映画 Lunch"]
    body = client.get("/api/expenses", params={"keyword": "ランチ", "category_ids": FOOD,
                                               "start": start}).json()
    assert ([e["memo"] for e in body["items"]], body["total_count"], body["total_amount"]) == (
        ["ランチ"], 1, 1000)


def test_list_expenses_paging(client, ids):
    body = client.get("/api/expenses", params={"limit": 2, "offset": 1}).json()
    assert [e["memo"] for e in body["items"]] == ["電車", "ランチ"]
    assert (body["total_count"], body["total_amount"], body["limit"], body["offset"]) == (4, 6500, 2, 1)
    body = client.get("/api/expenses", params={"limit": 2, "offset": 10}).json()
    assert (body["items"], body["total_count"]) == ([], 4)


@pytest.mark.parametrize("params, field", [
    ({"limit": 0}, "limit"), ({"limit": 1001}, "limit"), ({"offset": -1}, "offset"),
    ({"limit": "x"}, "limit"), ({"start": "2026-13-01"}, "start"), ({"end": "20261201"}, "end"),
    ({"start": "2026-12-02", "end": "2026-12-01"}, "end"), ({"category_ids": "x"}, "category_ids.0"),
])
def test_list_expenses_invalid_query(client, ids, params, field):
    assert_422(client.get("/api/expenses", params=params), field)


def test_list_expenses_multiple_query_errors(client):
    assert_422(client.get("/api/expenses", params={"limit": 0, "offset": -1}), "limit", "offset")


# ---- 支出の1件・登録・編集・削除 ----

def test_get_expense(client, ids):
    res = client.get(f"/api/expenses/{ids['電車']}")
    assert res.status_code == 200 and res.json()["memo"] == "電車"


def test_get_expense_not_found(client, ids):
    res = client.get("/api/expenses/999")
    assert res.status_code == 404 and res.json() == {"message": "支出が見つかりません"}


def test_create_expense(client, db_path):
    res = client.post("/api/expenses", headers=WRITE, json={
        "date": "2026-12-03", "amount": "￥1,234", "category_id": FOOD, "memo": "昼"})
    assert res.status_code == 201, res.text
    body = res.json()
    assert body == {"id": body["id"], "date": "2026-12-03", "amount": 1234, "category_id": FOOD,
                    "category_name": "食費", "memo": "昼"}
    assert [(e["id"], e["amount"]) for e in stored(db_path)] == [(body["id"], 1234)]


def test_create_expense_memo_is_optional(client):
    res = client.post("/api/expenses", headers=WRITE,
                      json={"date": "2026-12-03", "amount": 100, "category_id": FOOD})
    assert res.status_code == 201 and res.json()["memo"] == ""


def test_create_expense_multiple_errors(client, db_path):
    """複数の項目のエラーを、まとめて返す。"""
    res = client.post("/api/expenses", headers=WRITE,
                      json={"date": "2026-02-30", "amount": "0", "category_id": 999})
    errors = assert_422(res, "date", "amount", "category_id")
    assert "YYYY-MM-DD" in errors["date"] and "1円以上" in errors["amount"]
    assert "存在しないカテゴリ" in errors["category_id"]
    assert stored(db_path) == []


@pytest.mark.parametrize("payload, fields", [
    ({}, {"date", "amount", "category_id"}),
    ({"date": "2026-12-03", "amount": True, "category_id": FOOD}, {"amount"}),
    ({"date": "2026-12-03", "amount": 1.5, "category_id": FOOD}, {"amount"}),
    ({"date": "2026-12-03", "amount": 100, "category_id": "1"}, {"category_id"}),
    ({"date": 20261203, "amount": 100, "category_id": FOOD, "memo": 5}, {"date", "memo"}),
])
def test_create_expense_type_errors(client, db_path, payload, fields):
    assert_422(client.post("/api/expenses", headers=WRITE, json=payload), *fields)
    assert stored(db_path) == []


def test_create_expense_invalid_json(client):
    res = client.post("/api/expenses", headers={**WRITE, "Content-Type": "application/json"},
                      content=b"{not json")
    assert_422(res, "body")


def test_update_expense(client, ids, db_path):
    eid = ids["電車"]
    res = client.put(f"/api/expenses/{eid}", headers=WRITE, json={
        "date": "2026-11-30", "amount": "１，２３４", "category_id": FUN, "memo": "映画"})
    assert res.status_code == 200, res.text
    assert res.json() == {"id": eid, "date": "2026-11-30", "amount": 1234, "category_id": FUN,
                          "category_name": "娯楽", "memo": "映画"}
    assert next(e for e in stored(db_path) if e["id"] == eid)["amount"] == 1234


def test_update_expense_not_found(client, ids):
    res = client.put("/api/expenses/999", headers=WRITE,
                     json={"date": "2026-12-01", "amount": 1, "category_id": FOOD})
    assert res.status_code == 404


def test_update_expense_validation_before_not_found(client, ids):
    res = client.put("/api/expenses/999", headers=WRITE,
                     json={"date": "2026-12-01", "amount": "ー1", "category_id": FOOD})
    assert "マイナス" in assert_422(res, "amount")["amount"]


def test_delete_expense(client, ids, db_path):
    eid = ids["電車"]
    res = client.delete(f"/api/expenses/{eid}", headers=WRITE)
    assert res.status_code == 204 and res.content == b""
    assert eid not in [e["id"] for e in stored(db_path)]
    assert client.delete(f"/api/expenses/{eid}", headers=WRITE).status_code == 404


def test_bulk_delete(client, ids, db_path):
    res = client.post("/api/expenses/bulk-delete", headers=WRITE,
                      json={"ids": [ids["電車"], ids["ランチ"], 999, ids["電車"]]})
    assert res.status_code == 200 and res.json() == {"deleted": 2}
    assert [e["memo"] for e in stored(db_path)] == ["映画 Lunch", "先月のランチ"]


def test_bulk_delete_empty(client, ids, db_path):
    res = client.post("/api/expenses/bulk-delete", headers=WRITE, json={"ids": []})
    assert res.json() == {"deleted": 0} and len(stored(db_path)) == 4


@pytest.mark.parametrize("payload, field", [
    ({}, "ids"), ({"ids": ["a"]}, "ids.0"), ({"ids": "1"}, "ids"),
    ({"ids": list(range(10_001))}, "ids"),
])
def test_bulk_delete_invalid(client, ids, payload, field):
    assert_422(client.post("/api/expenses/bulk-delete", headers=WRITE, json=payload), field)


def test_bulk_delete_rolls_back_and_hides_details(client, ids, db_path):
    """途中で失敗したら1件も削除せず、500 では内部の情報を返さない。"""
    add_trigger(db_path, f"CREATE TRIGGER fail_del BEFORE DELETE ON expenses WHEN OLD.id = {ids['ランチ']} "
                         "BEGIN SELECT RAISE(ABORT, 'テスト用の失敗'); END")
    res = client.post("/api/expenses/bulk-delete", headers=WRITE,
                      json={"ids": [ids["電車"], ids["ランチ"]]})
    assert res.status_code == 500
    assert res.json() == {"message": "データベースの処理に失敗しました。変更は保存されていません。"}
    assert len(stored(db_path)) == 4


# ---- 集計 ----

def test_month_summary(client, ids):
    body = client.get("/api/reports/month-summary", params={"month": ym(THIS_MONTH)}).json()
    assert body == {"month": ym(THIS_MONTH), "total": 4500, "count": 3, "previous_total": 2000,
                    "difference": 2500, "change_rate": 1.25}


def test_month_summary_defaults_to_this_month(client, ids):
    assert client.get("/api/reports/month-summary").json()["month"] == ym(THIS_MONTH)


def test_month_summary_no_previous(client, ids):
    body = client.get("/api/reports/month-summary", params={"month": ym(LAST_MONTH)}).json()
    assert body["change_rate"] is None


@pytest.mark.parametrize("month", ["2026-13", "2026-1", "202612", "x"])
def test_month_summary_invalid_month(client, month):
    assert_422(client.get("/api/reports/month-summary", params={"month": month}), "month")


def test_category_totals(client, ids):
    body = client.get("/api/reports/category-totals", params={"month": ym(THIS_MONTH)}).json()
    assert body == [{"category_id": FUN, "category_name": "娯楽", "total": 3000},
                    {"category_id": FOOD, "category_name": "食費", "total": 1000},
                    {"category_id": TRANSPORT, "category_name": "交通費", "total": 500}]
    body = client.get("/api/reports/category-totals",
                      params={"start": LAST_MONTH.isoformat(), "end": LAST_MONTH.isoformat()}).json()
    assert body == [{"category_id": FOOD, "category_name": "食費", "total": 2000}]
    assert len(client.get("/api/reports/category-totals").json()) == 3  # 全期間


def test_category_totals_month_and_period_conflict(client):
    res = client.get("/api/reports/category-totals",
                     params={"month": ym(THIS_MONTH), "start": THIS_MONTH.isoformat()})
    assert_422(res, "month")


def test_trend(client, ids):
    body = client.get("/api/reports/trend").json()
    assert body["range"] == "6" and len(body["points"]) == 6
    assert body["points"][-1] == {"month": ym(THIS_MONTH), "total": 4500}
    assert body["points"][-2] == {"month": ym(LAST_MONTH), "total": 2000}
    assert (body["category_ids"], body["total_budget"], body["budget_line"]) == ([], None, None)
    body = client.get("/api/reports/trend", params={"range": "12", "category_ids": [TRANSPORT]}).json()
    assert len(body["points"]) == 12 and body["points"][-1]["total"] == 500
    assert body["category_ids"] == [TRANSPORT]
    assert len(client.get("/api/reports/trend", params={"range": "all"}).json()["points"]) == 2


def test_trend_budget_line(client, ids):
    client.put("/api/budgets", headers=WRITE, json={"total": 10000})
    assert client.get("/api/reports/trend").json()["budget_line"] == 10000
    body = client.get("/api/reports/trend", params={"category_ids": FOOD}).json()
    assert (body["total_budget"], body["budget_line"]) == (10000, None)


def test_trend_invalid_range(client):
    assert_422(client.get("/api/reports/trend", params={"range": "7"}), "range")


# ---- 予算 ----

def test_budgets_get_and_put(client, ids):
    assert client.get("/api/budgets").json() == {"total": None, "categories": []}
    res = client.put("/api/budgets", headers=WRITE, params={"month": ym(THIS_MONTH)},
                     json={"total": "￥５，０００", "categories": {str(FOOD): "1000", str(FUN): 2000,
                                                                str(TRANSPORT): None}})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["month"] == ym(THIS_MONTH)
    assert body["total"] == {"spent": 4500, "budget": 5000, "level": "warning", "percent": 90,
                             "remaining": 500, "over": 0, "progress": 0.9}
    assert [(c["category_id"], c["status"]["level"]) for c in body["categories"]] == [
        (FOOD, "warning"), (FUN, "over")]
    assert client.get("/api/budgets").json() == {
        "total": 5000,
        "categories": [{"category_id": FOOD, "category_name": "食費", "amount": 1000},
                       {"category_id": FUN, "category_name": "娯楽", "amount": 2000}]}


def test_budgets_put_blank_deletes(client, ids):
    client.put("/api/budgets", headers=WRITE, json={"total": 100, "categories": {"1": 300}})
    client.put("/api/budgets", headers=WRITE, json={"total": " ", "categories": {"1": None}})
    assert client.get("/api/budgets").json() == {"total": None, "categories": []}


def test_budgets_put_multiple_errors(client, ids):
    client.put("/api/budgets", headers=WRITE, json={"total": 100, "categories": {"1": 300}})
    res = client.put("/api/budgets", headers=WRITE, json={
        "total": "0", "categories": {"1": "500", "3": "ー1", "7": "1.5", "999": "10"}})
    errors = assert_422(res, "total", "categories.3", "categories.7", "categories.999")
    assert "存在しないカテゴリ" in errors["categories.999"]
    assert client.get("/api/budgets").json()["total"] == 100  # 何も保存していない


@pytest.mark.parametrize("payload, field", [
    ({}, "total"), ({"total": 1.5}, "total"), ({"total": 1, "categories": {"x": 1}}, "categories.x"),
    ({"total": 1, "categories": []}, "categories"),
])
def test_budgets_put_type_errors(client, payload, field):
    assert_422(client.put("/api/budgets", headers=WRITE, json=payload), field)


def test_budgets_put_rolls_back(client, ids, db_path):
    client.put("/api/budgets", headers=WRITE, json={"total": 100, "categories": {"1": 300}})
    add_trigger(db_path, "CREATE TRIGGER fail_fun BEFORE INSERT ON category_budgets "
                         "WHEN NEW.category_id = 7 BEGIN SELECT RAISE(ABORT, 'テスト用の失敗'); END")
    res = client.put("/api/budgets", headers=WRITE,
                     json={"total": 500, "categories": {"1": None, "3": 600, "7": 2000}})
    assert res.status_code == 500 and "テスト用" not in res.text
    assert client.get("/api/budgets").json()["total"] == 100


def test_budget_overview(client, ids):
    client.put("/api/budgets", headers=WRITE, json={"total": 1000, "categories": {"1": 1500}})
    body = client.get("/api/budgets/overview", params={"month": ym(LAST_MONTH)}).json()
    assert body["month"] == ym(LAST_MONTH)
    assert (body["total"]["spent"], body["total"]["level"]) == (2000, "over")
    assert body["categories"][0]["status"]["spent"] == 2000
    assert client.get("/api/budgets/overview").json()["month"] == ym(THIS_MONTH)
    assert_422(client.get("/api/budgets/overview", params={"month": "2026-00"}), "month")


# ---- CSV ----

CSV_OK = (
    "日付,金額,カテゴリ,メモ\n"
    "2026/11/03,\"¥1,200\",食費,取り込み1\n"
    "2026-11-04,３００,交通費,取り込み2\n"
).encode("utf-8")


def upload(client, path, data, **form):
    return client.post(path, headers=WRITE, files={"file": ("任意の名前.csv", data, "text/csv")},
                       data=form)


def test_export_csv(client, ids):
    res = client.get("/api/csv/export")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    assert res.headers["content-disposition"].startswith("attachment; filename=\"kakeibo_")
    assert res.content.startswith(b"\xef\xbb\xbf")
    lines = res.content.decode("utf-8-sig").splitlines()
    assert lines[0] == "日付,金額,カテゴリ,メモ" and len(lines) == 5
    assert lines[1].endswith("先月のランチ")  # 古い順


def test_export_csv_filtered(client, ids):
    res = client.get("/api/csv/export", params={"category_ids": FUN})
    assert res.content.decode("utf-8-sig").splitlines()[1:] == [
        f"{THIS_MONTH.replace(day=3).isoformat()},3000,娯楽,映画 Lunch"]
    assert_422(client.get("/api/csv/export", params={"start": "x"}), "start")


def test_csv_preview(client, ids, db_path):
    res = upload(client, "/api/csv/preview", CSV_OK)
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["encoding"], body["valid_count"], body["new_count"], body["duplicate_count"],
            body["can_import"], body["errors"]) == ("UTF-8", 2, 2, 0, True, [])
    assert body["head"][0] == {"line": 2, "date": "2026-11-03", "amount": 1200, "category_id": FOOD,
                               "category_name": "食費", "memo": "取り込み1", "duplicate": False}
    assert len(stored(db_path)) == 4  # DB は変更しない


def test_csv_preview_with_errors_and_duplicates(client, ids):
    data = (f"日付,金額,カテゴリ,メモ\n{THIS_MONTH.isoformat()},1000,食費,ランチ\n"
            "2026-11-05,500,食費,新規\n2026/02/30,100,食費,\n2026-11-05,0,外食,\n").encode()
    body = upload(client, "/api/csv/preview", data).json()
    assert (body["valid_count"], body["new_count"], body["duplicate_count"], body["can_import"]) == (
        2, 1, 1, False)
    assert [e["line"] for e in body["errors"]] == [4, 5]
    assert len(body["errors"][1]["reasons"]) == 2
    assert [r["duplicate"] for r in body["head"]] == [True, False]


@pytest.mark.parametrize("data, word", [
    ("日付,金額,メモ\n2026-11-01,100,x\n".encode(), "カテゴリ"),
    (b"\x82", "文字コード"),
    (b"", "空"),
])
def test_csv_preview_file_errors(client, data, word):
    assert word in assert_422(upload(client, "/api/csv/preview", data), "file")["file"]


def test_csv_preview_requires_file(client):
    assert_422(client.post("/api/csv/preview", headers=WRITE, data={"x": "1"}), "file")


def test_csv_preview_too_large_file(client):
    data = b"\xef\xbb\xbf" + "日付,金額,カテゴリ,メモ\n".encode() + b"#" * csv_io.MAX_BYTES
    res = upload(client, "/api/csv/preview", data)
    assert res.status_code == 413 and "5MB" in res.json()["message"]


def test_csv_preview_just_under_limit_is_not_413(client):
    data = "日付,金額,カテゴリ,メモ\n".encode()
    data += b"#" * (csv_io.MAX_BYTES - len(data))
    assert upload(client, "/api/csv/preview", data).status_code != 413  # ちょうど 5MB は受け付ける


def test_csv_import(client, ids, db_path):
    res = upload(client, "/api/csv/import", CSV_OK)
    assert res.status_code == 200 and res.json() == {"added": 2, "skipped_duplicates": 0}
    assert len(stored(db_path)) == 6


def test_csv_import_duplicates(client, ids, db_path):
    data = (f"日付,金額,カテゴリ,メモ\n{THIS_MONTH.isoformat()},1000,食費,ランチ\n"
            "2026-11-05,500,食費,新規\n").encode()
    assert upload(client, "/api/csv/import", data).json() == {"added": 1, "skipped_duplicates": 1}
    res = upload(client, "/api/csv/import", data, include_duplicates="true")
    assert res.json() == {"added": 2, "skipped_duplicates": 0}
    assert [e["memo"] for e in stored(db_path)].count("ランチ") == 2


def test_csv_import_with_error_rows(client, ids, db_path):
    res = upload(client, "/api/csv/import", CSV_OK + "2026/02/30,100,食費,\n".encode())
    assert "4行目" in assert_422(res, "rows")["rows"]
    assert len(stored(db_path)) == 4


def test_csv_import_invalid_flag(client):
    assert_422(upload(client, "/api/csv/import", CSV_OK, include_duplicates="maybe"),
               "include_duplicates")


def test_csv_import_rolls_back(client, ids, db_path):
    add_trigger(db_path, "CREATE TRIGGER fail_import BEFORE INSERT ON expenses "
                         "WHEN NEW.memo = '取り込み2' BEGIN SELECT RAISE(ABORT, 'テスト用の失敗'); END")
    res = upload(client, "/api/csv/import", CSV_OK)
    assert res.status_code == 500 and "テスト用" not in res.text
    assert len(stored(db_path)) == 4


# ---- 想定外のエラー・存在しないパス ----

def test_unexpected_error_returns_generic_500(client, monkeypatch, caplog):
    from kakeibo.services import categories

    def boom(conn):
        raise RuntimeError("secret /Users/someone/data SELECT * FROM expenses")

    monkeypatch.setattr(categories, "list_categories", boom)
    with caplog.at_level(logging.ERROR, logger="kakeibo.api"):
        res = client.get("/api/categories")
    assert res.status_code == 500
    assert res.json() == {"message": "サーバーでエラーが発生しました"}
    for secret in ("secret", "/Users", "SELECT", "Traceback", "RuntimeError"):
        assert secret not in res.text
    assert "secret" in caplog.text  # 詳細はログにだけ出す


def test_unknown_path_is_404_json(client):
    res = client.get("/api/nothing")
    assert res.status_code == 404 and "message" in res.json()


def test_method_not_allowed_is_json(client):
    res = client.patch("/api/categories", headers=WRITE)
    assert res.status_code == 405 and "message" in res.json()
