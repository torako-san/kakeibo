"""設定(環境変数から読む)。"""
import os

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
