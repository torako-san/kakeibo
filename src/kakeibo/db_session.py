"""DB 接続を作る場所(ここ1か所)。

接続は処理(リクエスト・画面の再実行)ごとに with 文で開いて閉じる。
sqlite3 の接続は作ったスレッドでしか使えないので、スレッドをまたいで使い回さない。
"""
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from os import PathLike

from kakeibo import config, db


@contextmanager
def session(path: str | PathLike[str] | None = None) -> Iterator[sqlite3.Connection]:
    """接続を開き、with を抜けるときに(例外でも)閉じる。path 省略時は config.db_path()。

    トランザクションは db.py の各関数が自分で確定する(ここではコミットしない)。
    """
    conn = db.connect(config.db_path() if path is None else path)
    # ロック待ちの上限。PRAGMA はプレースホルダを使えないので、整数にした定数だけを埋め込む
    conn.execute(f"PRAGMA busy_timeout = {int(config.BUSY_TIMEOUT_MS)}")
    try:
        yield conn
    finally:
        conn.close()


def initialize(path: str | PathLike[str] | None = None) -> None:
    """テーブルと初期カテゴリを用意する(何度呼んでもよい)。"""
    with session(path) as conn:
        db.init_db(conn)
