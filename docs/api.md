# kakeibo API(FastAPI)

将来の画面(Vue)から使う JSON の API です。中身は `docs/services.md` のサービス関数を呼ぶだけです。

- 起動: `uvicorn kakeibo.api.main:app --host 127.0.0.1 --port 8000 --app-dir src`
- 仕様書: <http://127.0.0.1:8000/docs>(Swagger UI)、`/openapi.json`

## 共通の決まり

- パスの先頭は `/api` です。リクエストとレスポンスは JSON(UTF-8)です。CSV の送受信だけは例外です。
- 値の形式:
  - 金額は整数(円)です。
    - **入力**では、文字列(「１２３４」「￥1,234」など)も受け付け、サーバーで正規化します。
    - **出力**は常に整数です。
  - 日付は `"YYYY-MM-DD"`、月は `"YYYY-MM"` です。
  - 予算の状態(`level`)は `"none"` / `"ok"` / `"warning"` / `"over"` のどれかです。
- クエリでカテゴリを複数指定するときは、繰り返して書きます(例: `?category_ids=1&category_ids=3`)。

## エラーの形式

どのエラーも `{"message": "画面に出せる短い文"}` の形です。422 のときだけ、項目ごとの理由 `errors` が付きます。

```json
{"message": "入力内容を確認してください", "errors": {"amount": "金額は1円以上で入力してください", "date": "日付は YYYY-MM-DD 形式で指定してください: '2026-02-30'"}}
```

| ステータス | いつ | 本文 |
|---|---|---|
| 400 | Host ヘッダーが許可されていない | `Invalid host header`(Starlette の標準) |
| 403 | 書き込み系で、カスタムヘッダーがない、または許可していない Origin | `message` |
| 404 | 対象がない(`NotFoundError`)、パスがない | `message` |
| 413 | リクエストまたは CSV ファイルが 5MB を超えた | `message` |
| 422 | 入力が不正(`ValidationError`、型や必須の誤り) | `message` と `errors`(項目名 → 理由) |
| 500 | DB の書き込みに失敗した(`StorageError`。変更は取り消し済み)、想定外のエラー | `message` だけ。詳細(スタックトレース・パス・SQL)はサーバーのログにだけ出す |

`errors` の項目名は、本文やクエリの名前です。入れ子のときは `.` でつなぎます(例: `categories.7`)。

## エンドポイント

書き込み系(POST・PUT・DELETE)には、ヘッダー `X-Kakeibo-Client: web` が必要です(なければ 403)。

| メソッド | パス | 入力 | 出力 | エラー |
|---|---|---|---|---|
| GET | `/api/health` | なし | `{"status": "ok"}` | なし |
| GET | `/api/categories` | なし | `Category[]`(id 順) | なし |
| GET | `/api/expenses` | クエリ: `start`, `end`(日付)、`category_ids`、`keyword`、`limit`(1〜1000、省略で全件)、`offset`(0以上、既定 0) | `ExpensePage` | 422 |
| GET | `/api/expenses/{id}` | なし | `Expense` | 404 |
| POST | `/api/expenses` | 本文: `ExpenseIn` | 201 `Expense`(保存した支出) | 403, 422, 500 |
| PUT | `/api/expenses/{id}` | 本文: `ExpenseIn` | `Expense`(保存した支出) | 403, 404, 422, 500 |
| DELETE | `/api/expenses/{id}` | なし | 204(本文なし) | 403, 404, 500 |
| POST | `/api/expenses/bulk-delete` | 本文: `{"ids": [1, 2]}`(1〜10,000件) | `{"deleted": 件数}` | 403, 422, 500 |
| GET | `/api/reports/month-summary` | クエリ: `month`(省略で今月) | `MonthSummary` | 422 |
| GET | `/api/reports/category-totals` | クエリ: `month`、または `start` / `end`(どちらも省略で全期間) | `CategoryTotal[]`(多い順) | 422 |
| GET | `/api/reports/trend` | クエリ: `range`(`6` / `12` / `all`、既定 `6`)、`category_ids` | `Trend` | 422 |
| GET | `/api/budgets` | なし | `BudgetSettings` | なし |
| PUT | `/api/budgets` | 本文: `BudgetIn`。クエリ: `month`(返す状態の月。省略で今月) | `BudgetOverview`(保存後の状態) | 403, 422, 500 |
| GET | `/api/budgets/overview` | クエリ: `month`(省略で今月) | `BudgetOverview` | 422 |
| GET | `/api/csv/export` | クエリ: `/api/expenses` と同じ絞り込み(`limit` / `offset` は無し)。何も指定しなければ全件 | `text/csv`(UTF-8 BOM 付き、日付の古い順、添付ファイル) | 422 |
| POST | `/api/csv/preview` | multipart: `file` | `ImportPreview`(DB は変更しない) | 403, 413, 422 |
| POST | `/api/csv/import` | multipart: `file`、`include_duplicates`(`true` / `false`、既定 `false`) | `ImportResult` | 403, 413, 422, 500 |

## エンドポイントの補足

- **`PUT /api/budgets`**:
  - `total` は必須です。`null` または空白で、全体予算を削除します。
  - `categories` は `{カテゴリ id: 金額}` です。値が `null` または空白なら、その予算を削除します。含めないカテゴリは変更しません。
- **`POST /api/csv/import`**: プレビューのあとでデータやカテゴリが変わった場合に備えて、検証と重複判定をやり直します。エラー行が1つでもあれば 422(`errors.rows`)になり、何も追加しません。
- **CSV のアップロード**: アップロードしたファイルの名前は使いません。

## 型

| 型 | 項目 |
|---|---|
| `Category` | `id`, `name` |
| `Expense` | `id`, `date`, `amount`, `category_id`, `category_name`, `memo` |
| `ExpenseIn` | `date`(必須、`"YYYY-MM-DD"`)、`amount`(必須、整数または文字列)、`category_id`(必須)、`memo`(既定 `""`) |
| `ExpensePage` | `items: Expense[]`(新しい順)、`total_count`(絞り込み後の全件数)、`total_amount`(絞り込み後の合計金額)、`limit`, `offset` |
| `MonthSummary` | `month`, `total`, `count`, `previous_total`, `difference`, `change_rate`(前月比。0.1 = +10%。前月が 0 なら `null`) |
| `CategoryTotal` | `category_id`, `category_name`, `total` |
| `Trend` | `range`, `category_ids`, `points: {month, total}[]`(古い順、支出のない月は 0)、`total_budget`, `budget_line`(全体予算の線。カテゴリで絞り込み中は `null`) |
| `BudgetSettings` | `total`(全体予算 または `null`)、`categories: {category_id, category_name, amount}[]` |
| `BudgetIn` | `total`(必須、整数・文字列・`null`)、`categories`(`{id: 整数・文字列・null}`、既定 `{}`) |
| `BudgetStatus` | `spent`, `budget`, `level`, `percent`, `remaining`, `over`, `progress`(進捗バー用の 0.0〜1.0) |
| `BudgetOverview` | `month`, `total: BudgetStatus \| null`、`categories: {category_id, category_name, status}[]` |
| `ImportPreview` | `encoding`, `valid_count`, `new_count`, `duplicate_count`, `errors: {line, reasons[]}[]`, `head: {line, date, amount, category_id, category_name, memo, duplicate}[]`(先頭5件), `can_import` |
| `ImportResult` | `added`, `skipped_duplicates` |

## セキュリティ

ローカルでだけ使う前提ですが、次の対策は必ず入れています。

- **待ち受け**: `127.0.0.1` にだけ限定します(LAN の他の機器からは接続できません)。
- **Host ヘッダー**: `localhost` と `127.0.0.1` だけを許可します(DNS リバインディング対策)。
- **CORS**:
  - 許可するのは `http://localhost:5173` と `http://127.0.0.1:5173` だけです(Vue の開発サーバー)。
  - 環境変数 `KAKEIBO_CORS_ORIGINS`(カンマ区切り)で変えられます。`*` は受け付けません。
- **書き込み系**:
  - `X-Kakeibo-Client: web` ヘッダーを必須にしています。他のサイトのフォームは独自ヘッダーを付けられないので、勝手な操作を防げます。
  - `Origin` ヘッダーがある場合は、許可した Origin か、API 自身(同じ Host)のときだけ通します。
  - 環境変数 `KAKEIBO_WEB_ORIGINS`(カンマ区切り)の Origin も、書き込みだけで許可します(CORS は広げません)。
    `http://127.0.0.1[:ポート]` と `http://localhost[:ポート]` だけを受け付けます。既定は空です(Docker の `kakeibo-web` が設定します)。
- **サイズの上限**: リクエストの本文は 5MB(と少しの余裕)まで、CSV ファイルは 5MB までです。超えたら 413 にします。
- **500 エラー**: 例外のメッセージやスタックトレースは返しません。

## 画面の配信(Docker の kakeibo-web)

環境変数 `KAKEIBO_WEB_DIST` に Vue のビルド結果(`frontend/dist`)の場所を指定すると、API と同じポートで画面も配信します。
未指定(既定)なら配信しません。エンドポイント(`/api/...`)の追加・変更はありません。

- `/api/...`・`/docs`・`/redoc`・`/openapi.json` は、これまでどおりです。`/api` の存在しないパスは 404 の JSON です。
- 拡張子のないその他のパス(`/`・`/abc` など)には `index.html` を返します。dist に無いファイル(`/assets/x.js` など)は 404 の JSON です。
- Host・書き込みのヘッダーと Origin・本文の上限の確認は、画面の配信にもかかります。
- 指定した場所に `index.html` が無いときは、起動しません。

詳しくは [docker.md](docker.md) を見てください。
