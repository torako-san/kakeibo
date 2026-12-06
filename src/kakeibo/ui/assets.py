"""画面用の CSS と HTML テンプレートを読み込む(読み込み処理はこのモジュールにまとめる)。

- CSS:        static/*.css      → style_tag() で <style> タグにして返す
- テンプレート: templates/*.html → render() で値を埋め込んで返す(string.Template の $name)

render() に渡した値は、すべて html.escape() を通してから埋め込む。
ユーザー入力(カテゴリ名・メモなど)が HTML として解釈されないようにするため。

テンプレートは読みやすいよう改行・字下げして書き、読み込むときに各行の前後の空白を
取り除いて1行につなげる(st.markdown では HTML 内の改行や空行が表示に影響するため)。
そのため、テンプレートの行頭・行末の空白には意味を持たせないこと。
"""
import html
from functools import cache
from pathlib import Path
from string import Template

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
TEMPLATE_DIR = BASE_DIR / "templates"


@cache
def _read(path: Path) -> str:
    """CSS・テンプレートのファイルを読む(UTF-8)。結果はプロセス内でキャッシュする。"""
    return path.read_text(encoding="utf-8")


def style_tag(name: str = "style.css") -> str:
    """static/ の CSS を、st.markdown(..., unsafe_allow_html=True) で出せる <style> タグにする。"""
    return f"<style>\n{_read(STATIC_DIR / name)}</style>"


@cache
def _template(name: str) -> Template:
    text = _read(TEMPLATE_DIR / name)
    return Template("".join(line.strip() for line in text.splitlines()))


def render(template: str, /, **values: object) -> str:
    """templates/ のテンプレートに値を埋め込む。値はすべて HTML エスケープする。

    template は位置引数のみ(テンプレートの変数に $name などを使えるようにするため)。
    足りない値があれば KeyError。
    """
    return _template(template).substitute({k: html.escape(str(v)) for k, v in values.items()})
