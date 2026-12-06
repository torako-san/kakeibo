import pytest

from kakeibo import money


@pytest.mark.parametrize(
    "text, expected",
    [
        ("1234", 1234),
        ("１２３４", 1234),            # 全角数字
        ("1,234", 1234),               # カンマ
        ("１，２３４", 1234),          # 全角カンマ
        ("1、234", 1234),              # 読点
        ("¥1,234", 1234),              # 円記号(半角)
        ("￥１２３４", 1234),          # 円記号(全角)
        ("1234円", 1234),
        ("¥1,234円", 1234),
        ("  1234  ", 1234),            # 前後の空白
        ("　１２３４　", 1234),  # 全角スペース
        ("¥ 1,234 円", 1234),          # 記号と数字の間の空白
        ("1", 1),
        ("0001200", 1200),
    ],
)
def test_parse_amount_normalizes(text, expected):
    result = money.parse_amount(text)
    assert result == expected
    assert type(result) is int


@pytest.mark.parametrize(
    "text, reason",
    [
        (None, "入力"),
        ("", "入力"),
        ("   ", "入力"),
        ("¥", "入力"),
        ("円", "入力"),
        ("abc", "数字"),
        ("12a4", "数字"),
        ("千円", "数字"),
        ("1.5", "小数"),
        ("１．５", "小数"),
        ("1234.0", "小数"),
        ("0", "1円以上"),
        ("０", "1円以上"),
        ("¥0円", "1円以上"),
        ("-100", "マイナス"),
        ("－１００", "マイナス"),      # 全角ハイフンマイナス
        ("−100", "マイナス"),          # U+2212 マイナス記号
        ("ー100", "マイナス"),          # 長音符
        ("‐100", "マイナス"),          # ハイフン
        ("100-", "マイナス"),
        ("1 234", "数字"),             # 数字の間の空白はあいまいなので不可
        ("99999999999999999999", "大きすぎ"),
    ],
)
def test_parse_amount_rejects(text, reason):
    with pytest.raises(ValueError, match=reason):
        money.parse_amount(text)


def test_parse_amount_error_is_value_error_subclass():
    """画面(st.error)や将来の API で ValueError として一律に扱えること。"""
    with pytest.raises(ValueError):
        money.parse_amount("abc")


def test_parse_amount_accepts_int():
    assert money.parse_amount(1500) == 1500
    with pytest.raises(ValueError):
        money.parse_amount(0)
    with pytest.raises(ValueError):
        money.parse_amount(True)
