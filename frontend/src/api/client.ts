// 型付きの API クライアント。URL は同一オリジンの /api(開発中は Vite のプロキシで FastAPI へ転送)
import { ApiRequestError, MESSAGES, isAbortError, toApiError } from './errors'
import type {
  BudgetInput, BudgetOverview, BudgetSettings, Category, CategoryTotal, DeleteResult, Expense, ExpenseInput,
  ExpensePage, ImportPreview, ImportResult, MonthSummary, Trend, TrendRange,
} from './types'
import type { ExpenseFilterQuery, ExpenseQuery } from '../lib/filters'
import { type YearMonth, toParam } from '../lib/month'

const BASE = '/api'
// 書き込み系に必須のヘッダー(API 側の WriteGuard。他のサイトからの書き込みを防ぐ)
const WRITE_HEADERS = { 'X-Kakeibo-Client': 'web' } as const

type Method = 'GET' | 'POST' | 'PUT' | 'DELETE'
type Query = Record<string, string | number | readonly number[] | undefined>
type Options = {
  query?: Query
  body?: unknown
  /** multipart/form-data で送る(Content-Type と boundary はブラウザが付ける)。 */
  form?: FormData
  signal?: AbortSignal
  /** 応答を JSON ではなく Blob(ファイル)として受け取る。 */
  blob?: boolean
}

function buildUrl(path: string, query?: Query): string {
  const params = new URLSearchParams()
  for (const [k, v] of Object.entries(query ?? {})) {
    if (v === undefined) continue
    // 配列は category_ids=1&category_ids=3 の形にする
    for (const item of Array.isArray(v) ? v : [v]) params.append(k, String(item))
  }
  const qs = params.toString()
  return `${BASE}${path}${qs ? `?${qs}` : ''}`
}

async function request<T>(method: Method, path: string, options: Options = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (method !== 'GET') Object.assign(headers, WRITE_HEADERS)
  const init: RequestInit = { method, headers }
  if (options.form !== undefined) {
    init.body = options.form
  } else if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    init.body = JSON.stringify(options.body)
  }
  if (options.signal) init.signal = options.signal

  let res: Response
  try {
    res = await fetch(buildUrl(path, options.query), init)
  } catch (e) {
    if (isAbortError(e)) throw e
    throw new ApiRequestError({ kind: 'network', status: 0, message: MESSAGES.network })
  }
  if (!res.ok) throw new ApiRequestError(await toApiError(res))
  if (res.status === 204) return undefined as T
  if (options.blob) return (await res.blob()) as T
  return (await res.json()) as T
}

function fileForm(file: File): FormData {
  const form = new FormData()
  form.append('file', file)
  return form
}

export const api = {
  // ---- 読み取り ----
  categories: (signal?: AbortSignal) => request<Category[]>('GET', '/categories', { signal }),
  monthSummary: (month: YearMonth, signal?: AbortSignal) =>
    request<MonthSummary>('GET', '/reports/month-summary', { query: { month: toParam(month) }, signal }),
  categoryTotals: (month: YearMonth, signal?: AbortSignal) =>
    request<CategoryTotal[]>('GET', '/reports/category-totals', { query: { month: toParam(month) }, signal }),
  trend: (range: TrendRange, signal?: AbortSignal) =>
    request<Trend>('GET', '/reports/trend', { query: { range }, signal }),
  budgets: (signal?: AbortSignal) => request<BudgetSettings>('GET', '/budgets', { signal }),
  budgetOverview: (month: YearMonth, signal?: AbortSignal) =>
    request<BudgetOverview>('GET', '/budgets/overview', { query: { month: toParam(month) }, signal }),

  expenses: (query: ExpenseQuery, signal?: AbortSignal) =>
    request<ExpensePage>('GET', '/expenses', { query, signal }),

  // ---- 書き込み(X-Kakeibo-Client: web を付ける) ----
  createExpense: (input: ExpenseInput) => request<Expense>('POST', '/expenses', { body: input }),
  updateExpense: (id: number, input: ExpenseInput) =>
    request<Expense>('PUT', `/expenses/${id}`, { body: input }),
  deleteExpense: (id: number) => request<void>('DELETE', `/expenses/${id}`),
  /** まとめて削除(サーバー側で1トランザクション。失敗したら1件も削除しない)。 */
  bulkDelete: (ids: readonly number[]) => request<DeleteResult>('POST', '/expenses/bulk-delete', { body: { ids } }),
  /** 予算を保存し(1トランザクション。1項目でも不正なら何も保存しない)、month の予算の状態を返す。 */
  updateBudgets: (input: BudgetInput, month?: YearMonth) =>
    request<BudgetOverview>('PUT', '/budgets', { body: input, query: { month: month ? toParam(month) : undefined } }),

  // ---- CSV ----
  /** 絞り込み条件に合う支出(条件なしなら全件)の CSV(UTF-8 BOM 付き)。 */
  exportCsv: (query: ExpenseFilterQuery, signal?: AbortSignal) =>
    request<Blob>('GET', '/csv/export', { query, signal, blob: true }),
  /** 取り込みの内容を確認する(DB は変更しない)。 */
  previewCsv: (file: File) => request<ImportPreview>('POST', '/csv/preview', { form: fileForm(file) }),
  importCsv: (file: File, includeDuplicates: boolean) => {
    const form = fileForm(file)
    form.append('include_duplicates', includeDuplicates ? 'true' : 'false')
    return request<ImportResult>('POST', '/csv/import', { form })
  },
}
