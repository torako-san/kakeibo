"""Vue のビルド結果(frontend/dist)を、API と同じポートで配信する(Docker の kakeibo-web 用)。

- KAKEIBO_WEB_DIST を指定したときだけ、ルーター(/api・/docs など)の後ろに "/" でマウントする。
  ミドルウェア(Host の検証・書き込みの保護・本文の上限)は、画面の配信にも同じようにかかる
- 画面は SPA なので、存在しないパス(/abc など)には index.html を返す。
  ただし /api 以下と、拡張子のあるファイル(/assets/x.js など)は 404 の JSON にする
- ファイルの探索は Starlette の StaticFiles に任せる(dist の外は読まない。シンボリックリンクはたどらない)
"""
from pathlib import Path, PurePosixPath

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.responses import Response
from starlette.staticfiles import StaticFiles
from starlette.types import Scope

from kakeibo import config

INDEX = "index.html"
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    # 他のサイトに iframe で埋め込ませない(クリックジャッキング対策)
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "frame-ancestors 'none'",
}


class SpaStaticFiles(StaticFiles):
    async def get_response(self, path: str, scope: Scope) -> Response:
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404)
        try:
            response = await super().get_response(path, scope)
            is_index = PurePosixPath(path).name == INDEX
        except HTTPException as exc:
            # ファイル名に拡張子があるもの(JS・画像など)は、index.html で代用しない
            if exc.status_code != 404 or "." in PurePosixPath(path).name:
                raise
            response = await super().get_response(INDEX, scope)
            is_index = True
        response.headers.update(SECURITY_HEADERS)
        if is_index:
            response.headers["Cache-Control"] = "no-cache"  # 新しいビルドをすぐ反映する
        elif path.startswith("assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"  # 名前にハッシュ付き
        return response


def install(app: FastAPI) -> None:
    """KAKEIBO_WEB_DIST があれば配信する。指定したのに index.html がなければ起動させない。"""
    directory = config.web_dist()
    if directory is None:
        return
    if not (Path(directory) / INDEX).is_file():
        raise RuntimeError(f"{config.WEB_DIST_ENV} に {INDEX} がありません: {directory}")
    app.mount("/", SpaStaticFiles(directory=directory), name="web")
