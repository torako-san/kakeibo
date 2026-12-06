"""サービス層の例外。

画面(Streamlit)や将来の API(FastAPI)は、この例外を見て表示や HTTP ステータスを決める。
db.py・money.py などが出す ValueError、sqlite3 の例外は、サービス層でこれらに変換する。
"""
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import contextmanager


class KakeiboError(Exception):
    """kakeibo のサービス層が出す例外の基底クラス。"""


class ValidationError(KakeiboError):
    """入力が不正。{項目名: 理由} を持ち、複数の項目のエラーをまとめて返せる。"""

    def __init__(self, errors: Mapping[str, str]):
        if not errors:
            raise ValueError("ValidationError には1つ以上の項目が必要です")
        self.errors: dict[str, str] = dict(errors)
        super().__init__(" / ".join(f"{field}: {reason}" for field, reason in self.errors.items()))


class NotFoundError(KakeiboError):
    """対象が存在しない。resource は種類("category" など)、key は探した値。"""

    def __init__(self, resource: str, key: object):
        self.resource = resource
        self.key = key
        super().__init__(f"{resource} が見つかりません: {key!r}")


class StorageError(KakeiboError):
    """DB への書き込みに失敗した。変更は取り消し済み(何も変わっていない)。元の例外は __cause__。"""


@contextmanager
def storage_errors() -> Iterator[None]:
    """ブロック内の sqlite3.Error を StorageError に変換する。"""
    try:
        yield
    except sqlite3.Error as e:
        raise StorageError("データベースへの書き込みに失敗しました") from e


@contextmanager
def value_errors_as(field: str) -> Iterator[None]:
    """ブロック内の ValueError を、項目 field の ValidationError に変換する。"""
    try:
        yield
    except ValueError as e:
        raise ValidationError({field: str(e)}) from e
