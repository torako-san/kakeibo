from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile

from kakeibo.api import models
from kakeibo.api.deps import OpenDb, client_header
from kakeibo.api.params import expense_filter
from kakeibo.schemas import ExpenseFilter
from kakeibo.services import csv_files

router = APIRouter(prefix="/csv", tags=["csv"])
write = [Depends(client_header)]
UPLOAD_ERRORS = {413: {"model": models.ErrorResponse}, 422: {"model": models.ErrorResponse}}
CsvFile = Annotated[UploadFile, File(description="CSV ファイル(5MB まで)")]


def read_upload(file: UploadFile) -> bytes:
    """アップロードされたファイルを読む。5MB を超えたら 413。ファイル名は使わない。"""
    data = file.file.read(csv_files.MAX_FILE_BYTES + 1)
    if len(data) > csv_files.MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="ファイルが大きすぎます(5MB まで)")
    return data


@router.get("/export", response_class=Response,
            responses={200: {"content": {"text/csv": {}}}, 422: {"model": models.ErrorResponse}})
def export_csv(open_db: OpenDb, flt: Annotated[ExpenseFilter, Depends(expense_filter)]) -> Response:
    """絞り込み条件に合う支出(何も指定しなければ全件)を CSV(UTF-8 BOM 付き、古い順)で返す。"""
    with open_db() as conn:
        data = csv_files.export_csv(conn, flt)
    return Response(
        content=data, media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="kakeibo_{date.today():%Y%m%d}.csv"'},
    )


@router.post("/preview", response_model=models.ImportPreview, dependencies=write,
             responses=UPLOAD_ERRORS)
def preview_import(file: CsvFile, open_db: OpenDb) -> dict:
    """取り込みの内容を確認する(DB は変更しない)。"""
    data = read_upload(file)
    with open_db() as conn:
        return csv_files.preview_import(conn, data).to_dict()


@router.post("/import", response_model=models.ImportResult, dependencies=write,
             responses=UPLOAD_ERRORS)
def import_csv(
    file: CsvFile,
    open_db: OpenDb,
    include_duplicates: Annotated[bool, Form(description="既存と重複する行も取り込む")] = False,
) -> dict:
    """CSV を取り込む(検証と重複判定をやり直し、1トランザクションで追加する)。"""
    data = read_upload(file)
    with open_db() as conn:
        return csv_files.import_csv(conn, data, include_duplicates).to_dict()
