"""API の境界で使う pydantic のモデル(入力の型の検証と、OpenAPI のスキーマ)。

services/ には pydantic を持ち込まない。入力はここで検証してから schemas.py の dataclass にして
サービスに渡し、出力はサービスの dataclass の to_dict() をここのモデルで検証して返す。
金額の正規化・日付の形式・存在しないカテゴリなどの中身の検証はサービス層で行う
(画面と API で同じ処理・同じ文言にするため)。ここでは JSON の型だけを確かめる。
"""
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainValidator, StrictInt, StrictStr, WithJsonSchema

from kakeibo import schemas

# ---- 入力の部品 ----


def _amount_input(value: object) -> int | str:
    # bool は int の一種なので除く。小数(float)も受け付けない(金額は整数の円)
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError("金額は整数または文字列で指定してください")
    return value


def _optional_amount_input(value: object) -> int | str | None:
    return None if value is None else _amount_input(value)


AmountInput = Annotated[
    int | str,
    PlainValidator(_amount_input),
    WithJsonSchema({"anyOf": [{"type": "integer"}, {"type": "string"}],
                    "description": "金額(円)。整数、または「１２３４」「￥1,234」などの文字列"}),
]
OptionalAmountInput = Annotated[
    int | str | None,
    PlainValidator(_optional_amount_input),
    WithJsonSchema({"anyOf": [{"type": "integer"}, {"type": "string"}, {"type": "null"}],
                    "description": "金額(円)。null または空白は「予算なし」(削除)"}),
]
# 日付の中身(存在する日付か・形式)はサービス層で確かめる。ここでは文字列であることだけ
DateInput = Annotated[StrictStr, Field(json_schema_extra={"format": "date"}, examples=["2026-12-06"])]
YearMonthStr = Annotated[str, Field(pattern=r"^\d{4}-\d{2}$", examples=["2026-12"])]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ExpenseIn(InputModel):
    date: DateInput = Field(description="YYYY-MM-DD")
    amount: AmountInput
    category_id: StrictInt
    memo: StrictStr = ""

    def to_schema(self) -> schemas.ExpenseIn:
        return schemas.ExpenseIn(self.date, self.amount, self.category_id, self.memo)


class BulkDeleteIn(InputModel):
    ids: Annotated[list[StrictInt], Field(max_length=10_000)]


class BudgetIn(InputModel):
    total: OptionalAmountInput = Field(description="全体の月額予算。null または空白で削除")
    categories: dict[int, OptionalAmountInput] = Field(
        default_factory=dict,
        description="{カテゴリ id: 金額}。null または空白で削除。含めないカテゴリは変更しない",
    )

    def to_schema(self) -> schemas.BudgetIn:
        return schemas.BudgetIn(total=self.total, categories=dict(self.categories))


# ---- 出力 ----


class Health(BaseModel):
    status: Literal["ok"]


class Category(BaseModel):
    id: int
    name: str


class Expense(BaseModel):
    id: int
    date: date
    amount: int
    category_id: int
    category_name: str
    memo: str


class ExpensePage(BaseModel):
    items: list[Expense]
    total_count: int = Field(description="絞り込み後の全件数(ページ分けの前)")
    total_amount: int = Field(description="絞り込み後の合計金額")
    limit: int | None
    offset: int


class DeleteResult(BaseModel):
    deleted: int = Field(description="実際に削除した件数(存在しない ID は数えない)")


class MonthSummary(BaseModel):
    month: YearMonthStr
    total: int
    count: int
    previous_total: int
    difference: int
    change_rate: float | None = Field(description="前月比の増減率(0.1 = +10%)。前月が 0 なら null")


class CategoryTotal(BaseModel):
    category_id: int
    category_name: str
    total: int


class TrendPoint(BaseModel):
    month: YearMonthStr
    total: int


class Trend(BaseModel):
    range: Literal["6", "12", "all"]
    category_ids: list[int]
    points: list[TrendPoint]
    total_budget: int | None
    budget_line: int | None = Field(description="全体予算の線。カテゴリで絞り込み中は null")


class BudgetStatus(BaseModel):
    spent: int
    budget: int | None
    level: Literal["none", "ok", "warning", "over"]
    percent: int | None
    remaining: int | None
    over: int
    progress: float | None = Field(description="進捗バー用(0.0〜1.0)")


class CategoryBudget(BaseModel):
    category_id: int
    category_name: str
    amount: int


class BudgetSettings(BaseModel):
    total: int | None
    categories: list[CategoryBudget]


class CategoryBudgetStatus(BaseModel):
    category_id: int
    category_name: str
    status: BudgetStatus


class BudgetOverview(BaseModel):
    month: YearMonthStr
    total: BudgetStatus | None
    categories: list[CategoryBudgetStatus]


class ImportErrorRow(BaseModel):
    line: int
    reasons: list[str]


class ImportPreviewRow(BaseModel):
    line: int
    date: date
    amount: int
    category_id: int
    category_name: str
    memo: str
    duplicate: bool


class ImportPreview(BaseModel):
    encoding: str
    valid_count: int
    new_count: int
    duplicate_count: int
    errors: list[ImportErrorRow]
    head: list[ImportPreviewRow]
    can_import: bool


class ImportResult(BaseModel):
    added: int
    skipped_duplicates: int


class ErrorResponse(BaseModel):
    message: str = Field(description="画面に出せる短い文")
    errors: dict[str, str] | None = Field(
        default=None, description="422 のときだけ。{項目名: 理由}"
    )
