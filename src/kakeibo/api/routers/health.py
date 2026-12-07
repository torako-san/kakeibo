from fastapi import APIRouter

from kakeibo.api import models

router = APIRouter(tags=["health"])


@router.get("/health", response_model=models.Health)
def health() -> dict:
    return {"status": "ok"}
