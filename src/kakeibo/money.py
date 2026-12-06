"""金額の入力値の正規化。画面(Streamlit)と将来の API で共通に使う。"""

import re
import unicodedata

# SQLite の INTEGER に入る上限
MAX_AMOUNT = 2**63 - 1

# 負の数とみなす記号(NFKC 正規化後)。長音符「ー」もマイナスの打ち間違いとして扱う
_MINUS_SIGNS = frozenset("-‐‑‒–—―−ー")
_SEPARATORS = (",", "、")
_DECIMAL = re.compile(r"[0-9]*\.[0-9]*")
_DIGITS = re.compile(r"[0-9]+")


class AmountError(ValueError):
    """金額として受け付けられない入力。メッセージはそのまま利用者に見せられる文言。"""


def parse_amount(value: str | int | None) -> int:
    """入力された金額を、1以上の整数(円)に正規化する。

    許容するもの: 全角数字、カンマ(「,」「，」「、」)、円記号(先頭の「¥」「￥」、末尾の「円」)、
    前後の空白(全角スペースを含む)。
    受け付けないもの(AmountError): 空、数字以外の文字、小数、0以下、マイナス記号
    (「-」「−」「ー」など)、数字の間の空白、大きすぎる値。
    """
    if isinstance(value, bool):
        raise AmountError("金額は数字で入力してください")
    text = "" if value is None else str(value)

    # 全角英数・記号を半角に(「１２３４」→「1234」、「￥」→「¥」、「，」→「,」)
    text = unicodedata.normalize("NFKC", text).strip()
    if text.startswith("¥"):
        text = text[1:].lstrip()
    if text.endswith("円"):
        text = text[:-1].rstrip()

    if not text:
        raise AmountError("金額を入力してください")
    if any(ch in _MINUS_SIGNS for ch in text):
        raise AmountError("マイナスの金額は入力できません")

    for sep in _SEPARATORS:
        text = text.replace(sep, "")
    if _DECIMAL.fullmatch(text):
        raise AmountError("小数は入力できません(1円単位の整数で入力してください)")
    if not _DIGITS.fullmatch(text):
        raise AmountError("金額は数字で入力してください")

    amount = int(text)
    if amount <= 0:
        raise AmountError("金額は1円以上で入力してください")
    if amount > MAX_AMOUNT:
        raise AmountError("金額が大きすぎます")
    return amount
