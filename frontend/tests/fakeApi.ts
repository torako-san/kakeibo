// テスト用の、メモリ上の API。fetch を置き換えて、画面全体の流れを確かめる
import { vi } from 'vitest'
import type { Expense } from '../src/api/types'

export const CATEGORIES = ['食費', '日用品', '交通費', '住居', '光熱費', '通信費', '娯楽', '衣服', '医療', 'その他']
  .map((name, i) => ({ id: i + 1, name }))

type Row = Omit<Expense, 'category_name'>
export type Call = { method: string; path: string; query: URLSearchParams; body: unknown }

function json(status: number, body: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

function normalizeAmount(raw: unknown): number | string {
  if (typeof raw !== 'string') return '金額は文字列で送ってください(テスト)'
  const s = raw.normalize('NFKC').replace(/[¥,円\s]/g, '')
  if (!/^\d+$/.test(s)) return '金額は数字で入力してください'
  const n = Number(s)
  return n >= 1 ? n : '金額は1円以上で入力してください'
}

export class FakeApi {
  rows: Row[] = []
  calls: Call[] = []
  nextId = 1
  failDelete = false

  add(date: string, amount: number, categoryId: number, memo: string): number {
    const id = this.nextId++
    this.rows.push({ id, date, amount, category_id: categoryId, memo })
    return id
  }

  private view(r: Row): Expense {
    return { ...r, category_name: CATEGORIES.find((c) => c.id === r.category_id)?.name ?? '?' }
  }

  private validate(body: Record<string, unknown>): { errors: Record<string, string>; row?: Omit<Row, 'id'> } {
    const errors: Record<string, string> = {}
    const amount = normalizeAmount(body.amount)
    if (typeof amount === 'string') errors.amount = amount
    if (typeof body.date !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(body.date)) errors.date = '日付を入力してください'
    if (!CATEGORIES.some((c) => c.id === body.category_id)) errors.category_id = '存在しないカテゴリです'
    if (Object.keys(errors).length) return { errors }
    return { errors, row: { date: body.date as string, amount: amount as number, category_id: body.category_id as number, memo: String(body.memo ?? '') } }
  }

  handle = async (url: string, init: RequestInit = {}): Promise<Response> => {
    const u = new URL(url, 'http://test')
    const method = init.method ?? 'GET'
    const body = init.body ? JSON.parse(String(init.body)) : undefined
    const path = u.pathname
    const q = u.searchParams
    this.calls.push({ method, path, query: q, body })
    const month = q.get('month') ?? ''
    const inMonth = this.rows.filter((r) => r.date.startsWith(month))
    if (method === 'GET') {
      if (path === '/api/categories') return json(200, CATEGORIES)
      if (path === '/api/reports/month-summary') {
        const total = inMonth.reduce((s, r) => s + r.amount, 0)
        return json(200, { month, total, count: inMonth.length, previous_total: 0, difference: total, change_rate: null })
      }
      if (path === '/api/reports/category-totals') return json(200, [])
      if (path === '/api/reports/trend') return json(200, { range: q.get('range'), category_ids: [], points: [], total_budget: null, budget_line: null })
      if (path === '/api/budgets/overview') return json(200, { month, total: null, categories: [] })
      if (path === '/api/expenses') {
        const ids = q.getAll('category_ids').map(Number)
        const kw = q.get('keyword') ?? ''
        const found = this.rows
          .filter((r) => (!q.get('start') || r.date >= q.get('start')!) && (!q.get('end') || r.date <= q.get('end')!))
          .filter((r) => ids.length === 0 || ids.includes(r.category_id))
          .filter((r) => r.memo.includes(kw))
          .sort((a, b) => (a.date === b.date ? b.id - a.id : a.date < b.date ? 1 : -1))
        const offset = Number(q.get('offset') ?? 0)
        const limit = q.get('limit') ? Number(q.get('limit')) : null
        return json(200, {
          items: found.slice(offset, limit === null ? undefined : offset + limit).map((r) => this.view(r)),
          total_count: found.length,
          total_amount: found.reduce((s, r) => s + r.amount, 0),
          limit, offset,
        })
      }
    }
    const header = new Headers(init.headers).get('X-Kakeibo-Client')
    if (header !== 'web') return json(403, { message: 'この操作は許可されていません' })
    if (method === 'POST' && path === '/api/expenses/bulk-delete') {
      if (this.failDelete) return json(500, { message: 'データベースの処理に失敗しました。変更は保存されていません。' })
      const ids: number[] = body.ids
      const before = this.rows.length
      this.rows = this.rows.filter((r) => !ids.includes(r.id))
      return json(200, { deleted: before - this.rows.length })
    }
    if (method === 'POST' && path === '/api/expenses') {
      const { errors, row } = this.validate(body)
      if (!row) return json(422, { message: '入力内容を確認してください', errors })
      const id = this.add(row.date, row.amount, row.category_id, row.memo)
      return json(201, this.view({ id, ...row }))
    }
    const m = /^\/api\/expenses\/(\d+)$/.exec(path)
    if (method === 'PUT' && m) {
      const { errors, row } = this.validate(body)
      if (!row) return json(422, { message: '入力内容を確認してください', errors })
      const target = this.rows.find((r) => r.id === Number(m[1]))
      if (!target) return json(404, { message: '支出が見つかりません' })
      Object.assign(target, row)
      return json(200, this.view(target))
    }
    return json(404, { message: '見つかりません' })
  }

  install() {
    vi.stubGlobal('fetch', vi.fn(this.handle))
    return this
  }

  writes() {
    return this.calls.filter((c) => c.method !== 'GET')
  }
}
