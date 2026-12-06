# サービス層の一覧

画面(Streamlit、将来は Vue)や API(将来は FastAPI)から呼ぶ関数の一覧です。
将来の API のエンドポイント設計の元にします。

## 共通の決まり

- 場所は `src/kakeibo/services/` です。Streamlit には依存しません。
- 第1引数の `conn` は、`db_session.session()` で開いた接続です。リクエストごとに開いて閉じます。
- 入出力の型は `kakeibo.schemas` にあります(frozen の dataclass)。`to_dict()` で JSON にできる dict になります。
  - 金額は整数(円)です。表示用の整形(「¥1,234」)はしません。
  - 日付は `date`(JSON では `"YYYY-MM-DD"`。文字列で渡す場合も `YYYY-MM-DD` の形だけを受け付ける)、月は `YearMonth`(JSON では `"YYYY-MM"`)です。
- 金額の入力は、整数または文字列(「１２３４」「￥1,234」「1,234円」など)を受け付けます。`money.parse_amount` で正規化します。
- 書き込み系の関数は、1回の呼び出しが1つのトランザクションです。途中で失敗したら何も変更しません。

## 例外(`kakeibo.errors`)

| 例外 | 意味 | 属性 | API での想定 |
|---|---|---|---|
| `ValidationError` | 入力が不正。複数の項目をまとめて返す | `errors: dict[str, str]`(項目名 → 理由) | 422 |
| `NotFoundError` | 対象が存在しない | `resource`, `key` | 404 |
| `StorageError` | DB への書き込みに失敗した(変更は取り消し済み) | `__cause__` に元の `sqlite3.Error` | 500 |

どれも `KakeiboError` のサブクラスです。

## 読み取り

| 関数 | 入力 | 出力 | 例外 |
|---|---|---|---|
| `categories.list_categories(conn)` | なし | `list[CategoryOut]`(id 順) | なし |
| `categories.get_category(conn, category_id)` | `int` | `CategoryOut` | `NotFoundError` |
| `expenses.list_expenses(conn, flt=None)` | `ExpenseFilter \| None` | `list[ExpenseOut]`(新しい順) | `ValidationError`(`start` / `end`) |
| `expenses.list_expenses_page(conn, flt=None, limit=None, offset=0)` | `ExpenseFilter \| None`、`limit`(1〜1000、None は全件)、`offset`(0以上) | `ExpensePage`(その範囲の支出と、絞り込み後の全件数・合計) | `ValidationError`(`start` / `end` / `limit` / `offset`) |
| `expenses.get_expense(conn, expense_id)` | `int` | `ExpenseOut` | `NotFoundError` |
| `expenses.summarize_expenses(conn, flt=None)` | `ExpenseFilter \| None` | `ExpenseTotals`(合計・件数) | `ValidationError`(`start` / `end`) |
| `reports.month_summary(conn, month)` | `YearMonth` | `MonthSummary`(合計・件数・前月比) | なし |
| `reports.category_totals(conn, month=None, *, start=None, end=None)` | `YearMonth` または期間。省略で全期間 | `list[CategoryTotal]`(多い順) | `ValidationError`(`month`:月と期間の同時指定、`start` / `end`) |
| `reports.monthly_trend(conn, range_key="6", category_ids=(), today=None)` | `"6"` / `"12"` / `"all"`、カテゴリ ID | `Trend`(各月の合計、全体予算の線の値) | `ValidationError`(`range`) |
| `budgets.get_budget_settings(conn)` | なし | `BudgetSettings`(全体・カテゴリ別の予算額) | なし |
| `budgets.budget_overview(conn, month)` | `YearMonth` | `BudgetOverview`(使用額・使用率・状態) | なし |
| `csv_files.export_csv(conn, flt=None)` | `ExpenseFilter \| None`(省略で全件) | `bytes`(UTF-8 BOM 付き CSV、古い順) | `ValidationError`(`start` / `end`) |
| `csv_files.preview_import(conn, data, head=5)` | `bytes`(CSV ファイル) | `ImportPreview`(文字コード・件数・エラー行・重複・先頭数件)。DB は変更しない | `ValidationError`(`file`) |

## 書き込み

| 関数 | 入力 | 出力 | 例外 |
|---|---|---|---|
| `expenses.create_expense(conn, data)` | `ExpenseIn` | `ExpenseOut`(保存した支出) | `ValidationError`(`date` / `amount` / `category_id` / `memo`)、`StorageError` |
| `expenses.update_expense(conn, expense_id, data)` | `int`, `ExpenseIn` | `ExpenseOut`(保存した支出) | `ValidationError`(入力の検証が先)、`NotFoundError`、`StorageError` |
| `expenses.delete_expense(conn, expense_id)` | `int` | なし | `NotFoundError`、`StorageError` |
| `expenses.delete_expenses(conn, expense_ids)` | `Iterable[int]` | `int`(実際に削除した件数。存在しない ID は数えない) | `StorageError` |
| `budgets.save_budgets(conn, data, month=None)` | `BudgetIn`、`YearMonth`(省略で今月) | `BudgetOverview`(保存後の状態) | `ValidationError`(`total` / `categories.<id>`)、`StorageError` |
| `csv_files.import_csv(conn, data, include_duplicates)` | `bytes`, `bool` | `ImportResult`(追加件数・重複で飛ばした件数) | `ValidationError`(`file`:ファイル全体の問題、`rows`:エラー行あり)、`StorageError` |

## 補足

- **CSV の取り込み**: `import_csv` は、プレビューのあとでデータやカテゴリが変わった場合に備えて、検証と重複判定をやり直します。
- **予算の入力**: `BudgetIn.categories` は `{カテゴリ id: 金額}` です。金額が `None` または空白なら、その予算を削除します。含まれないカテゴリは変更しません。
  - エラーの項目名は `budgets.TOTAL_FIELD`(`"total"`)と `budgets.category_field(id)`(`"categories.<id>"`)です。
- **入力の検証**: `services/validation.py` にあります。
  - `amount` / `optional_amount` は金額の正規化です。
  - `ErrorCollector` は複数の項目のエラーを集めます。
- **API との対応**: API のエンドポイントとの対応は docs/api.md にあります。
