"""画面用の CSS・HTML テンプレートの読み込みと、値の埋め込み(エスケープ)のテスト。"""
import pytest

from kakeibo.ui import assets


# ---- エスケープ ----

@pytest.mark.parametrize("raw, escaped", [
    ('<script>alert("x")</script>', "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;"),
    ('"引用" & <b>太字</b>', "&quot;引用&quot; &amp; &lt;b&gt;太字&lt;/b&gt;"),
    ("it's", "it&#x27;s"),
])
def test_render_escapes_values(raw, escaped):
    out = assets.render("card_title.html", title=raw)
    assert escaped in out
    assert raw not in out


def test_render_escapes_attribute_values():
    """属性値(data-name)に " を入れても、属性の外に出ない。"""
    out = assets.render(
        "budget_row.html", level="ok", data_name='x" onmouseover="alert(1)', name="x",
        spent="¥0", budget="¥1", progress="0.0%", percent=0, left="残り ¥1",
    )
    assert 'data-name="x&quot; onmouseover=&quot;alert(1)"' in out
    assert 'onmouseover="' not in out


def test_render_requires_all_values():
    with pytest.raises(KeyError):
        assets.render("card_title.html")


# ---- 出力が分離前と同じ ----

def test_budget_row_matches_previous_html():
    out = assets.render(
        "budget_row.html", level="ok", data_name="食費", name="食費",
        spent="¥500", budget="¥1,000", progress="50.0%", percent=50, left="残り ¥500",
    )
    assert out == (
        '<div class="budget-row level-ok" data-name="食費">'
        '<div class="budget-head"><span class="budget-name">食費</span>'
        '<span class="budget-amounts">¥500 / ¥1,000</span></div>'
        '<div class="budget-bar"><div class="budget-fill" style="width: 50.0%">'
        "</div></div>"
        '<div class="budget-foot"><span>50%</span>'
        '<span class="budget-left">残り ¥500</span></div>'
        "</div>"
    )


def test_small_fragments_match_previous_html():
    assert assets.render("card_title.html", title="予算") == "<p class='card-title'>予算</p>"
    assert (
        assets.render("month_label.html", label="2026年12月")
        == "<div class='month-label'>2026年12月</div>"
    )


# ---- CSS ----

def test_style_tag_wraps_css():
    tag = assets.style_tag()
    assert tag.startswith("<style>") and tag.rstrip().endswith("</style>")
    for selector in (".block-container", ".budget-fill", ".level-over .budget-fill",
                     '.st-key-budget-dialog [data-testid="InputInstructions"]'):
        assert selector in tag


def test_missing_asset_raises():
    with pytest.raises(FileNotFoundError):
        assets.render("no_such_template.html")
