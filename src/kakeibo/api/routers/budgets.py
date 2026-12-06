from fastapi import APIRouter, Depends

from kakeibo.api import models
from kakeibo.api.deps import OpenDb, client_header
from kakeibo.api.params import MonthQuery, month_or_this_month
from kakeibo.services import budgets

router = APIRouter(prefix="/budgets", tags=["budgets"])
ERRORS = {422: {"model": models.ErrorResponse}}


@router.get("", response_model=models.BudgetSettings)
def get_budgets(open_db: OpenDb) -> dict:
    """予算の設定値(全体と、設定したカテゴリ)。"""
    with open_db() as conn:
        return budgets.get_budget_settings(conn).to_dict()


@router.put("", response_model=models.BudgetOverview, dependencies=[Depends(client_header)],
            responses=ERRORS)
def save_budgets(body: models.BudgetIn, open_db: OpenDb, month: MonthQuery = None) -> dict:
    """予算を保存し(1トランザクション)、month の予算の状態を返す。"""
    ym = month_or_this_month(month)
    with open_db() as conn:
        return budgets.save_budgets(conn, body.to_schema(), month=ym).to_dict()


@router.get("/overview", response_model=models.BudgetOverview, responses=ERRORS)
def budget_overview(open_db: OpenDb, month: MonthQuery = None) -> dict:
    """月の予算の状態(使用額・使用率・状態)。"""
    ym = month_or_this_month(month)
    with open_db() as conn:
        return budgets.budget_overview(conn, ym).to_dict()
