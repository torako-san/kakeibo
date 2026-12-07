from fastapi import APIRouter

from kakeibo.api import models
from kakeibo.api.deps import OpenDb
from kakeibo.services import categories

router = APIRouter(tags=["categories"])


@router.get("/categories", response_model=list[models.Category])
def list_categories(open_db: OpenDb) -> list[dict]:
    """カテゴリ一覧(id 順)。"""
    with open_db() as conn:
        return [c.to_dict() for c in categories.list_categories(conn)]
