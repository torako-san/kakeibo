// 型付きの API クライアント。URL は同一オリジンの /api(開発中は Vite のプロキシで FastAPI へ転送)
import { ApiRequestError, MESSAGES, isAbortError, toApiError } from './errors'
import type {
  BudgetInput, BudgetOverview, BudgetSettings, Category, CategoryTotal, DeleteResult, Expense, ExpenseInput,
  ExpensePage, MonthSummary, Trend, TrendRange,
} from './types'
import type { ExpenseQuery } from '../lib/filters'
import { type YearMonth, toParam } from '../lib/month'

const BASE = '/api'
// 書き込み系に必須のヘッダー(API 側の WriteGuard。他のサイトからの書き込みを防ぐ)
const WRITE_HEADERS = { 'X-Kakeibo-Client': 'web' } as const

type Method = 'GET' | 'POST' | 'PUT' | 'DELETE'
type Query = Record<string, string | number | readonly number[] | undefined>
type Options = { query?: Query; body?: unknown; signal?: AbortSignal }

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
  if (options.body !== undefined) {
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
  return (await res.json()) as T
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
  updateBudgets: (input: BudgetInput) => request<BudgetSettings>('PUT', '/budgets', { body: input }),
}
