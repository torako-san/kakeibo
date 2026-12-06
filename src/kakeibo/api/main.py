"""API のアプリを作る。起動: uvicorn kakeibo.api.main:app --host 127.0.0.1 --port 8000 --app-dir src

ミドルウェアは外側から順に:
TrustedHost(Host の検証)→ CORS → WriteGuard(書き込み系のヘッダー・Origin)→ BodySizeLimit(5MB)
"""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from kakeibo import config, db_session
from kakeibo.api import error_handlers
from kakeibo.api.routers import budgets, categories, csv_files, expenses, health, reports
from kakeibo.api.security import BodySizeLimitMiddleware, WriteGuardMiddleware
from kakeibo.services.csv_files import MAX_FILE_BYTES

# 本文の上限: CSV ファイル(5MB)に、multipart の区切りなどの余裕を足す
MAX_REQUEST_BYTES = MAX_FILE_BYTES + 64 * 1024


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    db_session.initialize()  # テーブルと初期カテゴリを用意する(何度呼んでもよい)
    yield


def create_app() -> FastAPI:
    origins = config.cors_origins()  # 不正な値("*" など)なら ValueError で起動させない
    app = FastAPI(
        title="kakeibo API",
        version="1.0.0",
        description="支出管理アプリ kakeibo の API。書き込み系には X-Kakeibo-Client: web ヘッダーが必要",
        lifespan=lifespan,
        debug=False,  # 500 でスタックトレースを返さない
    )
    error_handlers.install(app)
    for module in (health, categories, expenses, reports, budgets, csv_files):
        app.include_router(module.router, prefix="/api")

    # add_middleware は後から足したものほど外側になる
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=MAX_REQUEST_BYTES)
    app.add_middleware(WriteGuardMiddleware, allowed_origins=origins)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", config.CLIENT_HEADER],
        allow_credentials=False,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(config.ALLOWED_HOSTS))
    return app


app = create_app()
