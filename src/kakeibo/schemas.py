"""サービス層の入出力の型(標準の dataclass、すべて frozen)。

- 金額は整数(円)。「¥1,234」などの表示用の整形はここでは行わない(画面側の仕事)
- 日付は datetime.date、月は YearMonth
- to_dict() で JSON にしやすい dict にする。日付は "YYYY-MM-DD"、月は "YYYY-MM"、
  状態(Level)は文字列("ok" など)、タプルはリストになる
"""
import datetime as dt
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, fields
from enum import Enum

from kakeibo import budget, period
from kakeibo.errors import ValidationError

_YEAR_MONTH = re.compile(r"(\d{4})-(\d{2})")


def _jsonable(value: object) -> object:
    if isinstance(value, YearMonth):
        return str(value)
    if isinstance(value, Schema):
        return value.to_dict()
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dt.date):
        return value.isoformat()
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, Mapping):
        return {k: _jsonable(v) for k, v in value.items()}
    return value


class Schema:
    """to_dict() を持たせるための基底クラス。"""

    def to_dict(self) -> dict:
        return {f.name: _jsonable(getattr(self, f.name)) for f in fields(self)}


# ---- 月 ----

@dataclass(frozen=True, order=True)
class YearMonth(Schema):
    """年と月。並べ替え・比較ができる。文字列にすると "YYYY-MM"。"""

    year: int
    month: int

    def __post_init__(self):
        if not (1 <= self.year <= 9999 and 1 <= self.month <= 12):
            raise ValidationError({"month": f"年月が正しくありません: {self.year}-{self.month}"})

    def __str__(self) -> str:
        return f"{self.year:04d}-{self.month:02d}"

    @classmethod
    def from_date(cls, value: dt.date) -> "YearMonth":
        return cls(value.year, value.month)

    @classmethod
    def parse(cls, text: str) -> "YearMonth":
        """"YYYY-MM" を読む。不正なら ValidationError(項目 "month")。"""
        m = _YEAR_MONTH.fullmatch(text or "")
        if m is None:
            raise ValidationError({"month": f"年月は YYYY-MM 形式で指定してください: {text!r}"})
        return cls(int(m[1]), int(m[2]))

    @property
    def first_day(self) -> dt.date:
        return dt.date(self.year, self.month, 1)

    @property
    def last_day(self) -> dt.date:
        return self.bounds()[1]

    def bounds(self) -> tuple[dt.date, dt.date]:
        """月の初日と末日。"""
        return period.month_bounds(self.first_day)

    def shift(self, n: int) -> "YearMonth":
        """n か月ずらした月(n は負でもよい)。"""
        return YearMonth.from_date(period.shift_month(self.first_day, n))


# ---- カテゴリ・支出 ----

@dataclass(frozen=True)
class CategoryOut(Schema):
    id: int
    name: str


@dataclass(frozen=True)
class ExpenseFilter(Schema):
    """支出の絞り込み条件(すべて AND)。未指定の条件では絞り込まない。

    start / end は両端を含む。category_ids はいずれかに一致。keyword はメモの部分一致。
    """

    start: dt.date | None = None
    end: dt.date | None = None
    category_ids: tuple[int, ...] = ()
    keyword: str = ""


@dataclass(frozen=True)
class ExpenseOut(Schema):
    id: int
    date: dt.date
    amount: int
    category_id: int
    category_name: str
    memo: str

    @classmethod
    def from_row(cls, row: Mapping) -> "ExpenseOut":
        """db.list_expenses の1行から作る。"""
        return cls(
            id=row["id"], date=dt.date.fromisoformat(row["date"]), amount=row["amount"],
            category_id=row["category_id"], category_name=row["category_name"], memo=row["memo"],
        )


@dataclass(frozen=True)
class ExpensePage(Schema):
    """支出の一覧の1ページ分と、絞り込み後の全体の件数・合計。"""

    items: tuple[ExpenseOut, ...]  # 新しい順
    total_count: int               # 絞り込み後の全件数(ページ分けの前)
    total_amount: int              # 絞り込み後の合計金額
    limit: int | None              # 1ページの件数(None は全件)
    offset: int


@dataclass(frozen=True)
class ExpenseTotals(Schema):
    """絞り込み条件に合う支出の合計と件数。"""

    total: int
    count: int


# ---- 集計 ----

@dataclass(frozen=True)
class MonthSummary(Schema):
    month: YearMonth
    total: int
    count: int
    previous_total: int          # 前月の合計
    difference: int              # total - previous_total
    change_rate: float | None    # 前月比の増減率(0.1 = +10%)。前月が0なら None


@dataclass(frozen=True)
class CategoryTotal(Schema):
    category_id: int
    category_name: str
    total: int


@dataclass(frozen=True)
class TrendPoint(Schema):
    month: YearMonth
    total: int


@dataclass(frozen=True)
class Trend(Schema):
    range: str                    # "6" / "12" / "all"
    category_ids: tuple[int, ...]  # 絞り込み中のカテゴリ(空ならすべて)
    points: tuple[TrendPoint, ...]  # 古い月から順。支出のない月は 0
    total_budget: int | None      # 全体予算(未設定なら None)
    budget_line: int | None       # 全体予算の線に使う値。カテゴリで絞り込み中は None


# ---- 予算 ----

@dataclass(frozen=True)
class BudgetStatus(Schema):
    """予算に対する使用状況(kakeibo.budget.evaluate の結果)。"""

    spent: int
    budget: int | None
    level: budget.Level
    percent: int | None      # 使用率(%、切り捨て)
    remaining: int | None    # 残り(超過時は 0)
    over: int                # 超過額
    progress: float | None   # 進捗バー用(0.0〜1.0)

    @classmethod
    def from_status(cls, status: budget.BudgetStatus) -> "BudgetStatus":
        return cls(**{f.name: getattr(status, f.name) for f in fields(cls)})


@dataclass(frozen=True)
class CategoryBudget(Schema):
    """カテゴリ別の月額予算の設定値。"""

    category_id: int
    category_name: str
    amount: int


@dataclass(frozen=True)
class BudgetSettings(Schema):
    total: int | None                       # 全体の月額予算(未設定なら None)
    categories: tuple[CategoryBudget, ...]  # 予算を設定したカテゴリ(カテゴリ id 順)


@dataclass(frozen=True)
class CategoryBudgetStatus(Schema):
    category_id: int
    category_name: str
    status: BudgetStatus


@dataclass(frozen=True)
class BudgetOverview(Schema):
    month: YearMonth
    total: BudgetStatus | None                    # 全体予算の状態(未設定なら None)
    categories: tuple[CategoryBudgetStatus, ...]  # 予算を設定したカテゴリだけ(カテゴリ id 順)


# ---- 書き込みの入力 ----

@dataclass(frozen=True)
class ExpenseIn(Schema):
    """支出の登録・編集の入力。検証はサービス層で行う。

    date は date または "YYYY-MM-DD"。amount は整数または文字列(「１２３４」「￥1,234」など)。
    """

    date: dt.date | str
    amount: int | str | None
    category_id: int
    memo: str = ""


@dataclass(frozen=True)
class BudgetIn(Schema):
    """予算の保存の入力。金額は整数または文字列。None・空白は「予算なし」(削除)。

    categories: {カテゴリ id: 金額}。含まれないカテゴリは変更しない。
    """

    total: int | str | None
    categories: Mapping[int, int | str | None] = field(default_factory=dict)


# ---- CSV の取り込み ----

@dataclass(frozen=True)
class ImportErrorRow(Schema):
    line: int                 # ファイル上の行番号(ヘッダーが1行目)
    reasons: tuple[str, ...]

    @property
    def message(self) -> str:
        return " / ".join(self.reasons)


@dataclass(frozen=True)
class ImportPreviewRow(Schema):
    line: int
    date: dt.date
    amount: int
    category_id: int
    category_name: str
    memo: str
    duplicate: bool           # 既存の支出と重複している


@dataclass(frozen=True)
class ImportPreview(Schema):
    encoding: str                        # 判定した文字コード("UTF-8" など)
    valid_count: int                     # エラーのない行の数(重複を含む)
    new_count: int                       # そのうち重複でない行の数
    duplicate_count: int                 # そのうち既存と重複する行の数
    errors: tuple[ImportErrorRow, ...]   # エラー行(1行でもあれば取り込めない)
    head: tuple[ImportPreviewRow, ...]   # エラーのない行の先頭数件
    can_import: bool                     # エラー行がなく、取り込める行がある

    def count_to_import(self, include_duplicates: bool) -> int:
        """取り込み予定の件数。"""
        return self.valid_count if include_duplicates else self.new_count


@dataclass(frozen=True)
class ImportResult(Schema):
    added: int                # 追加した件数
    skipped_duplicates: int   # 重複のため追加しなかった件数
