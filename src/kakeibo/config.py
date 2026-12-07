"""設定(環境変数から読む)。"""
import os
import re

from kakeibo import db

DB_ENV = "KAKEIBO_DB"
# これまでの環境変数。既存のテスト・手順のため、KAKEIBO_DB が未指定のときに使う
LEGACY_DB_ENV = "KAKEIBO_DB_PATH"
DEFAULT_DB_PATH = db.DEFAULT_DB_PATH  # data/kakeibo.db


def db_path() -> str:
    """DB ファイルのパス。KAKEIBO_DB → KAKEIBO_DB_PATH → data/kakeibo.db の順(空文字は未指定扱い)。

    呼び出すたびに環境変数を読む(テストで切り替えられるようにするため)。
    """
    return os.environ.get(DB_ENV) or os.environ.get(LEGACY_DB_ENV) or DEFAULT_DB_PATH


# SQLite のロック待ちの上限(ミリ秒)。Streamlit 版と API を同時に動かすと、書き込みが重なることがある
BUSY_TIMEOUT_MS = 5000


# ---- API(FastAPI)----

# Host ヘッダーとして受け付ける名前(DNS リバインディング対策)
ALLOWED_HOSTS = ("localhost", "127.0.0.1")

# CORS で許可する Origin(Vue の開発サーバー)。KAKEIBO_CORS_ORIGINS(カンマ区切り)で変えられる
CORS_ENV = "KAKEIBO_CORS_ORIGINS"
DEFAULT_CORS_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")
_ORIGIN = re.compile(r"https?://[A-Za-z0-9.\-]+(:[0-9]{1,5})?")

# 書き込み系(POST・PUT・DELETE)に必須のヘッダー(他のサイトのフォームからの送信を防ぐ)
CLIENT_HEADER = "X-Kakeibo-Client"
CLIENT_HEADER_VALUE = "web"


# API から配信する画面(Vue のビルド結果 frontend/dist)の場所。未指定なら配信しない(API だけ)
WEB_DIST_ENV = "KAKEIBO_WEB_DIST"

# 配信した画面の Origin(Docker で公開するポート)。書き込みの Origin 確認だけで許可し、CORS は広げない。
# カンマ区切り。127.0.0.1 か localhost の http://ホスト:ポート だけを受け付ける。既定は空(従来どおり)
WEB_ORIGINS_ENV = "KAKEIBO_WEB_ORIGINS"
_LOCAL_ORIGIN = re.compile(r"http://(127\.0\.0\.1|localhost)(:[0-9]{1,5})?")


def web_dist() -> str | None:
    """画面の配信元のディレクトリ。未指定(空)なら None。"""
    value = os.environ.get(WEB_DIST_ENV, "").strip()
    return value or None


def web_origins() -> list[str]:
    """書き込みを許可する、配信した画面の Origin。ローカル以外・パス付き・* は ValueError(起動させない)。"""
    raw = os.environ.get(WEB_ORIGINS_ENV, "")
    origins = [o.strip() for o in raw.split(",") if o.strip()]
    for origin in origins:
        if not _LOCAL_ORIGIN.fullmatch(origin):
            raise ValueError(
                f"{WEB_ORIGINS_ENV} には http://127.0.0.1:ポート か http://localhost:ポート だけを"
                f"指定できます: {origin!r}"
            )
    return origins


def cors_origins() -> list[str]:
    """CORS で許可する Origin の一覧。"*" や、パス付きなどの不正な値は ValueError(起動させない)。"""
    raw = os.environ.get(CORS_ENV)
    if not raw or not raw.strip():
        return list(DEFAULT_CORS_ORIGINS)
    origins = [o.strip() for o in raw.split(",") if o.strip()]
    for origin in origins:
        if not _ORIGIN.fullmatch(origin):
            raise ValueError(
                f"{CORS_ENV} には http(s)://ホスト[:ポート] の形だけを指定できます(* は不可): {origin!r}"
            )
    return origins
