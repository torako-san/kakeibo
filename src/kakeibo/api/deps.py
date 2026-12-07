"""エンドポイントが使う依存性。

DB 接続について: エンドポイントは同期関数(def)で、FastAPI はスレッドプールで実行する。
yield の依存性で接続を作ると、作るスレッドと使うスレッドが別になり得る(sqlite3 の接続は、
作ったスレッドでしか使えない)。そのため依存性では「接続を開く関数」を渡し、エンドポイントの中で
with open_db() as conn: として、リクエストごとに同じスレッドで開いて閉じる。
"""
import sqlite3
from collections.abc import Callable
from contextlib import AbstractContextManager
from typing import Annotated

from fastapi import Depends, Header

from kakeibo import config, db_session

SessionOpener = Callable[[], AbstractContextManager[sqlite3.Connection]]


def get_session_opener() -> SessionOpener:
    """DB 接続を開く関数(db_session.session)。テストで差し替えられる。"""
    return db_session.session


OpenDb = Annotated[SessionOpener, Depends(get_session_opener)]


def client_header(
    x_kakeibo_client: Annotated[str | None, Header(
        description=f"書き込み系に必須。値は {config.CLIENT_HEADER_VALUE!r}"
                    "(確認は security.WriteGuardMiddleware が行う)",
        examples=[config.CLIENT_HEADER_VALUE],
    )] = None,
) -> None:
    """OpenAPI(/docs)に、書き込み系のヘッダーの入力欄を出すためだけの依存性。"""
