"""CSV の書き出しと取り込み(プレビュー → 実行の2段階)。

CSV の解析・重複判定は kakeibo.csv_io にあり、ここでは DB と組み合わせるだけ。
"""
import sqlite3

from kakeibo import csv_io, db
from kakeibo.errors import ValidationError, storage_errors, value_errors_as
from kakeibo.schemas import (
    ExpenseFilter, ImportErrorRow, ImportPreview, ImportPreviewRow, ImportResult,
)
from kakeibo.services import categories, expenses

HEAD_ROWS = 5  # プレビューで返す先頭の行数
MAX_FILE_BYTES = csv_io.MAX_BYTES  # 受け付ける CSV ファイルの大きさの上限(5MB)


# ---- 書き出し ----

def export_csv(conn: sqlite3.Connection, flt: ExpenseFilter | None = None) -> bytes:
    """絞り込み条件に合う支出(省略時は全件)を、日付の古い順に CSV(UTF-8 BOM 付き)にする。"""
    rows = [e.to_dict() for e in expenses.list_expenses(conn, flt)]
    return csv_io.export_csv(reversed(rows))  # list_expenses は新しい順なので逆にする


# ---- 取り込み ----

def _plan(conn: sqlite3.Connection, data: bytes) -> csv_io.ImportPlan:
    """CSV を検証し、いまの DB の内容と照らして重複を判定する。"""
    names = {c.name: c.id for c in categories.list_categories(conn)}
    try:
        result = csv_io.parse_csv(data, names)
    except csv_io.CsvError as e:
        raise ValidationError({"file": str(e)}) from e
    dates = [r.expense_date for r in result.rows]
    existing = db.list_expenses(conn, start=min(dates), end=max(dates)) if dates else []
    return csv_io.build_plan(result, existing)


def preview_import(conn: sqlite3.Connection, data: bytes, head: int = HEAD_ROWS) -> ImportPreview:
    """取り込みの内容を確認する(DB は変更しない)。

    ファイル全体の問題(文字コード・必須列・サイズ・行数・空)は、項目 "file" の ValidationError。
    行ごとの問題は errors に入れて返す(1行でもあれば can_import は False)。
    """
    plan = _plan(conn, data)
    duplicate_lines = {r.line for r in plan.duplicates}
    return ImportPreview(
        encoding=plan.encoding,
        valid_count=len(plan.rows),
        new_count=len(plan.new),
        duplicate_count=len(plan.duplicates),
        errors=tuple(ImportErrorRow(e.line, e.reasons) for e in plan.errors),
        head=tuple(
            ImportPreviewRow(
                line=r.line, date=r.expense_date, amount=r.amount, category_id=r.category_id,
                category_name=r.category_name, memo=r.memo, duplicate=r.line in duplicate_lines,
            )
            for r in plan.rows[:head]
        ),
        can_import=plan.can_import,
    )


def import_csv(conn: sqlite3.Connection, data: bytes, include_duplicates: bool) -> ImportResult:
    """CSV を取り込む。1回のトランザクションで追加し、途中で失敗したら何も追加しない。

    プレビューのあとでデータやカテゴリが変わっている場合に備え、検証と重複判定をやり直す。
    - エラー行があれば、項目 "rows" の ValidationError(何も追加しない)
    - include_duplicates が False なら、既存と重複する行は追加しない
    """
    plan = _plan(conn, data)
    if plan.errors:
        details = "、".join(f"{e.line}行目: {e.message}" for e in plan.errors)
        raise ValidationError({"rows": f"エラーの行があるため取り込めません({details})"})
    to_import = plan.rows_to_import(include_duplicates)
    with storage_errors(), value_errors_as("rows"):
        added = db.add_expenses(
            conn, [(r.expense_date, r.amount, r.category_id, r.memo) for r in to_import]
        )
    return ImportResult(added=added, skipped_duplicates=len(plan.rows) - added)
