from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from kakeibo.api import models
from kakeibo.api.deps import OpenDb, client_header
from kakeibo.api.params import expense_filter
from kakeibo.schemas import ExpenseFilter
from kakeibo.services import expenses

router = APIRouter(prefix="/expenses", tags=["expenses"])
write = [Depends(client_header)]
ERRORS = {422: {"model": models.ErrorResponse}}


@router.get("", response_model=models.ExpensePage, responses=ERRORS)
def list_expenses(
    open_db: OpenDb,
    flt: Annotated[ExpenseFilter, Depends(expense_filter)],
    limit: Annotated[int | None, Query(description="1〜1000。省略で全件")] = None,
    offset: Annotated[int, Query(description="0 以上")] = 0,
) -> dict:
    """支出の一覧(新しい順)。絞り込み後の全件数と合計も返す。"""
    with open_db() as conn:
        return expenses.list_expenses_page(conn, flt, limit=limit, offset=offset).to_dict()


@router.get("/{expense_id}", response_model=models.Expense,
            responses={404: {"model": models.ErrorResponse}})
def get_expense(expense_id: int, open_db: OpenDb) -> dict:
    with open_db() as conn:
        return expenses.get_expense(conn, expense_id).to_dict()


@router.post("", status_code=201, response_model=models.Expense, dependencies=write,
             responses=ERRORS)
def create_expense(body: models.ExpenseIn, open_db: OpenDb) -> dict:
    """支出を登録し、保存した支出を返す。"""
    with open_db() as conn:
        return expenses.create_expense(conn, body.to_schema()).to_dict()


@router.put("/{expense_id}", response_model=models.Expense, dependencies=write,
            responses={**ERRORS, 404: {"model": models.ErrorResponse}})
def update_expense(expense_id: int, body: models.ExpenseIn, open_db: OpenDb) -> dict:
    """支出を更新し、保存した支出を返す。入力の検証(422)が、対象の有無(404)より先。"""
    with open_db() as conn:
        return expenses.update_expense(conn, expense_id, body.to_schema()).to_dict()


@router.delete("/{expense_id}", status_code=204, dependencies=write,
               responses={404: {"model": models.ErrorResponse}})
def delete_expense(expense_id: int, open_db: OpenDb) -> Response:
    with open_db() as conn:
        expenses.delete_expense(conn, expense_id)
    return Response(status_code=204)


@router.post("/bulk-delete", response_model=models.DeleteResult, dependencies=write,
             responses=ERRORS)
def bulk_delete(body: models.BulkDeleteIn, open_db: OpenDb) -> dict:
    """まとめて削除する(1トランザクション。途中で失敗したら1件も削除しない)。"""
    with open_db() as conn:
        return {"deleted": expenses.delete_expenses(conn, body.ids)}
