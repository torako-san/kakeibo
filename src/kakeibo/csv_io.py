"""CSV の書き出し・読み込み・検証(純粋関数)。DB や画面には依存しない。"""

import csv
import io
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date

from kakeibo import money

MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS = 10_000

COLUMNS = ("日付", "金額", "カテゴリ", "メモ")
REQUIRED_COLUMNS = ("日付", "金額", "カテゴリ")

# 表計算ソフトが数式として解釈する先頭文字(CSV インジェクション対策)。
# 指定の「= + - @」に加え、OWASP の推奨に合わせてタブと CR も対象にする
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

_DATE_PATTERNS = (
    re.compile(r"(\d{4})-(\d{2})-(\d{2})"),       # YYYY-MM-DD
    re.compile(r"(\d{4})/(\d{1,2})/(\d{1,2})"),   # YYYY/MM/DD, YYYY/M/D
)
_BOM = b"\xef\xbb\xbf"


class CsvError(ValueError):
    """ファイル全体として読み込めない(文字コード・列・サイズなど)。文言は利用者向け。"""


# ---- 書き出し ----

def escape_formula(text: str) -> str:
    """数式として実行されうるセルの先頭に「'」を付ける。"""
    return "'" + text if text.startswith(FORMULA_PREFIXES) else text


def unescape_formula(text: str) -> str:
    """escape_formula で付けた「'」を外す(書き出したファイルを取り込み直すため)。"""
    if text.startswith("'") and text[1:].startswith(FORMULA_PREFIXES):
        return text[1:]
    return text


def export_csv(expenses: Iterable[Mapping]) -> bytes:
    """支出を CSV(UTF-8 BOM 付き・CRLF)にする。行は渡された順に書く。

    expenses: db.list_expenses の行(date, amount, category_name, memo を使う)
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(COLUMNS)
    for e in expenses:
        writer.writerow([
            e["date"],
            e["amount"],
            escape_formula(e["category_name"]),
            escape_formula(e["memo"]),
        ])
    return buffer.getvalue().encode("utf-8-sig")


# ---- 読み込み ----

@dataclass(frozen=True)
class ImportRow:
    line: int            # ファイル上の行番号(ヘッダーが1行目)
    expense_date: date
    amount: int
    category_id: int
    category_name: str
    memo: str

    @property
    def key(self) -> tuple[str, int, int, str]:
        """重複判定のキー(日付・金額・カテゴリ・メモ)。"""
        return (self.expense_date.isoformat(), self.amount, self.category_id, self.memo)


@dataclass(frozen=True)
class RowError:
    line: int
    reasons: tuple[str, ...]

    @property
    def message(self) -> str:
        return " / ".join(self.reasons)


@dataclass(frozen=True)
class ParseResult:
    rows: list[ImportRow]
    errors: list[RowError]
    encoding: str


def decode_csv(data: bytes) -> tuple[str, str]:
    """バイト列を文字列にする。(文字列, 判定した文字コード名) を返す。

    UTF-8(BOM 付き)→ UTF-8 → Shift_JIS(cp932)の順に試す。
    """
    if len(data) > MAX_BYTES:
        raise CsvError(f"ファイルが大きすぎます(5MB まで。このファイルは {len(data):,} バイト)")
    if data.startswith(_BOM):
        try:
            return data[len(_BOM):].decode("utf-8"), "UTF-8(BOM付き)"
        except UnicodeDecodeError:
            pass
    else:
        for codec, label in (("utf-8", "UTF-8"), ("cp932", "Shift_JIS")):
            try:
                return data.decode(codec), label
            except UnicodeDecodeError:
                continue
    raise CsvError("文字コードを判定できません。UTF-8 または Shift_JIS で保存してください")


def parse_date(text: str) -> date:
    """YYYY-MM-DD / YYYY/MM/DD / YYYY/M/D を date にする。不正なら ValueError。"""
    value = text.strip()
    for pattern in _DATE_PATTERNS:
        if m := pattern.fullmatch(value):
            try:
                return date(int(m[1]), int(m[2]), int(m[3]))
            except ValueError:
                raise ValueError(f"日付が存在しません: 「{value}」") from None
    raise ValueError(
        f"日付の形式が正しくありません: 「{value}」(YYYY-MM-DD または YYYY/MM/DD)"
    )


def _read_header(header: list[str]) -> dict[str, int]:
    names = [h.strip() for h in header]
    duplicated = sorted({n for n in names if n and names.count(n) > 1})
    if duplicated:
        raise CsvError(f"列名が重複しています: {'、'.join(duplicated)}")
    index = {name: i for i, name in enumerate(names) if name in COLUMNS}
    missing = [c for c in REQUIRED_COLUMNS if c not in index]
    if missing:
        raise CsvError(
            f"必須の列がありません: {'、'.join(missing)}(1行目に 日付,金額,カテゴリ,メモ の列名が必要です)"
        )
    return index


def parse_csv(data: bytes, categories: Mapping[str, int]) -> ParseResult:
    """CSV を読み、取り込める行とエラー行に分ける。

    categories: {カテゴリ名: id}。カテゴリ名は前後の空白を除いて完全一致したものだけ受け付ける。
    ファイル全体の問題(文字コード・必須列・サイズ・行数)は CsvError。
    """
    text, encoding = decode_csv(data)
    if not text.strip():
        raise CsvError("CSV が空です")

    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        index = _read_header(next(reader))
        rows: list[ImportRow] = []
        errors: list[RowError] = []
        count = 0
        for cells in reader:
            if not any(c.strip() for c in cells):
                continue  # 空行は無視
            count += 1
            if count > MAX_ROWS:
                raise CsvError("行数が多すぎます(10,000行まで)")
            row, reasons = _parse_row(reader.line_num, cells, index, categories)
            if reasons:
                errors.append(RowError(reader.line_num, tuple(reasons)))
            else:
                rows.append(row)
    except csv.Error as e:
        raise CsvError(f"CSV として読み込めません({reader.line_num}行目: {e})") from None
    return ParseResult(rows, errors, encoding)


def _parse_row(
    line: int, cells: list[str], index: Mapping[str, int], categories: Mapping[str, int]
) -> tuple[ImportRow | None, list[str]]:
    def cell(name: str) -> str:
        i = index.get(name)
        return cells[i] if i is not None and i < len(cells) else ""

    reasons: list[str] = []
    expense_date = amount = category_id = None
    try:
        expense_date = parse_date(cell("日付"))
    except ValueError as e:
        reasons.append(str(e))
    try:
        amount = money.parse_amount(cell("金額"))
    except ValueError as e:
        reasons.append(f"金額: {e}")
    category_name = unescape_formula(cell("カテゴリ").strip())
    if category_name in categories:
        category_id = categories[category_name]
    else:
        reasons.append(f"カテゴリ「{category_name}」は存在しません(新しいカテゴリは作りません)")
    if reasons:
        return None, reasons
    memo = unescape_formula(cell("メモ"))
    return ImportRow(line, expense_date, amount, category_id, category_name, memo), []


# ---- 取り込み計画(重複の判定) ----

@dataclass(frozen=True)
class ImportPlan:
    rows: list[ImportRow]        # エラーのない行(ファイル順)
    duplicates: list[ImportRow]  # rows のうち既存の支出と重複する行
    errors: list[RowError]
    encoding: str
    _duplicate_lines: frozenset[int] = field(default=frozenset(), repr=False)

    @property
    def new(self) -> list[ImportRow]:
        return [r for r in self.rows if r.line not in self._duplicate_lines]

    @property
    def can_import(self) -> bool:
        """エラー行が1件もなく、取り込める行があるときだけ取り込める。"""
        return not self.errors and bool(self.rows)

    def rows_to_import(self, include_duplicates: bool) -> list[ImportRow]:
        return list(self.rows) if include_duplicates else self.new


def build_plan(result: ParseResult, existing: Iterable[Mapping]) -> ImportPlan:
    """既存の支出と照らして重複を判定する。

    日付・金額・カテゴリ・メモがすべて同じ支出が既にあれば重複とする。
    既存1件につきファイルの1行だけを重複とみなす(既存1件に対しファイルに同じ行が2つあれば、
    1つは重複・1つは新規)。
    existing: db.list_expenses の行
    """
    remaining = Counter(
        (e["date"], e["amount"], e["category_id"], e["memo"]) for e in existing
    )
    duplicates = []
    for row in result.rows:
        if remaining[row.key] > 0:
            remaining[row.key] -= 1
            duplicates.append(row)
    return ImportPlan(
        rows=list(result.rows),
        duplicates=duplicates,
        errors=list(result.errors),
        encoding=result.encoding,
        _duplicate_lines=frozenset(r.line for r in duplicates),
    )
