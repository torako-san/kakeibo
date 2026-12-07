// 明細の絞り込み条件と、API のクエリの組み立て(純粋な関数)
import { type YearMonth, toParam } from './month'

export type ExpenseFilters = {
  keyword: string
  categoryIds: number[]
  start: string // YYYY-MM-DD。空なら指定なし
  end: string
}

/** 絞り込み条件だけのクエリ(CSV の書き出しでも使う)。 */
export type ExpenseFilterQuery = {
  keyword?: string
  category_ids?: number[]
  start?: string
  end?: string
}

export type ExpenseQuery = ExpenseFilterQuery & { limit: number; offset: number }

export const PAGE_SIZE = 20

export function monthRange(ym: YearMonth): { start: string; end: string } {
  const lastDay = new Date(Date.UTC(ym.year, ym.month, 0)).getUTCDate()
  const prefix = toParam(ym)
  return { start: `${prefix}-01`, end: `${prefix}-${String(lastDay).padStart(2, '0')}` }
}

export function defaultFilters(ym: YearMonth): ExpenseFilters {
  return { keyword: '', categoryIds: [], ...monthRange(ym) }
}

/** 期間だけを、その月に置き換える(キーワード・カテゴリはそのまま)。 */
export function withMonth(filters: ExpenseFilters, ym: YearMonth): ExpenseFilters {
  return { ...filters, categoryIds: [...filters.categoryIds], ...monthRange(ym) }
}

function normalizedIds(ids: readonly number[]): number[] {
  return [...new Set(ids)].sort((a, b) => a - b)
}

export function toExpenseQuery(filters: ExpenseFilters, page: number, pageSize: number): ExpenseQuery {
  return { ...toFilterQuery(filters), limit: pageSize, offset: page * pageSize }
}

/** 絞り込み条件を API のクエリにする(キーワードは前後の空白を除き、空なら送らない)。 */
export function toFilterQuery(filters: ExpenseFilters): ExpenseFilterQuery {
  const query: ExpenseFilterQuery = {}
  const keyword = filters.keyword.trim()
  if (keyword) query.keyword = keyword
  const ids = normalizedIds(filters.categoryIds)
  if (ids.length) query.category_ids = ids
  if (filters.start) query.start = filters.start
  if (filters.end) query.end = filters.end
  return query
}

export function sameFilters(a: ExpenseFilters, b: ExpenseFilters): boolean {
  return a.keyword === b.keyword && a.start === b.start && a.end === b.end
    && normalizedIds(a.categoryIds).join(',') === normalizedIds(b.categoryIds).join(',')
}

export function pageCount(total: number, pageSize: number): number {
  return Math.max(1, Math.ceil(total / pageSize))
}

/** 「21〜40件目」 */
export function pageRangeLabel(page: number, pageSize: number, total: number, shown: number): string {
  if (total === 0 || shown === 0) return ''
  const first = page * pageSize + 1
  return `${first}〜${first + shown - 1}件目`
}
