"""書き込み系の保護と、リクエストの大きさの上限(ASGI ミドルウェア)。

Host ヘッダーの検証(TrustedHostMiddleware)と CORS(CORSMiddleware)は Starlette の標準を使い、
main.py で組み込む。
"""
from collections.abc import Iterable

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from kakeibo import config

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
FORBIDDEN_MESSAGE = "この操作は許可されていません"
TOO_LARGE_MESSAGE = "送信するデータが大きすぎます(5MB まで)"


class WriteGuardMiddleware:
    """書き込み系(POST・PUT・PATCH・DELETE)を、次の両方を満たすときだけ通す。満たさなければ 403。

    - X-Kakeibo-Client: web ヘッダーがある。他のサイトの HTML フォームは独自ヘッダーを付けられず、
      付けようとすると CORS の事前確認で止まるので、勝手な操作(CSRF)を防げる
    - Origin ヘッダーがあるなら、許可した Origin か、API 自身(同じ Host。/docs から試す場合)
    本文を読む前に判定する。
    """

    def __init__(self, app: ASGIApp, allowed_origins: Iterable[str]) -> None:
        self.app = app
        self.allowed_origins = frozenset(allowed_origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] in UNSAFE_METHODS:
            headers = Headers(scope=scope)
            if (headers.get(config.CLIENT_HEADER) != config.CLIENT_HEADER_VALUE
                    or not self._origin_allowed(scope, headers)):
                response = JSONResponse(status_code=403, content={"message": FORBIDDEN_MESSAGE})
                await response(scope, receive, send)
                return
        await self.app(scope, receive, send)

    def _origin_allowed(self, scope: Scope, headers: Headers) -> bool:
        origin = headers.get("origin")
        if origin is None:  # curl などブラウザ以外。独自ヘッダーの確認だけで通す
            return True
        if origin in self.allowed_origins:
            return True
        host = headers.get("host")
        return host is not None and origin == f"{scope.get('scheme', 'http')}://{host}"


class BodySizeLimitMiddleware:
    """本文が max_bytes を超えるリクエストを 413 にする(Content-Length がない分割送信も数える)。

    本文は上限まで読んでから、後ろのアプリに渡し直す(上限が 5MB 程度なのでメモリに載せてよい)。
    """

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in UNSAFE_METHODS:
            await self.app(scope, receive, send)
            return
        length = Headers(scope=scope).get("content-length")
        if length is not None and (not length.isdigit() or int(length) > self.max_bytes):
            await self._too_large(scope, receive, send)
            return

        chunks: list[bytes] = []
        total = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body = message.get("body", b"")
            total += len(body)
            if total > self.max_bytes:
                await self._too_large(scope, receive, send)
                return
            chunks.append(body)
            if not message.get("more_body", False):
                break

        replayed = False

        async def replay() -> Message:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
            return await receive()

        await self.app(scope, replay, send)

    @staticmethod
    async def _too_large(scope: Scope, receive: Receive, send: Send) -> None:
        response = JSONResponse(status_code=413, content={"message": TOO_LARGE_MESSAGE})
        await response(scope, receive, send)
