// fakeApi(D2)に、予算と CSV の API を足したもの(fakeApi.ts は変更しない)
import { CATEGORIES, FakeApi } from './fakeApi'

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

/** 金額の正規化(テスト用の簡易版)。空欄は null(予算なし)。 */
function budgetAmount(raw: unknown): number | null | string {
  if (raw === null || raw === undefined) return null
  const s = String(raw).normalize('NFKC').replace(/[¥,円\s]/g, '')
  if (s === '') return null
  if (/^[-ー−]/.test(String(raw).normalize('NFKC').trim())) return 'マイナスの金額は入力できません'
  if (!/^\d+$/.test(s)) return '金額は数字で入力してください'
  return Number(s) >= 1 ? Number(s) : '金額は1円以上で入力してください'
}

function validDate(s: string): boolean {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s)
  if (!m) return false
  const d = new Date(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])))
  return d.getUTCMonth() === Number(m[2]) - 1 && d.getUTCDate() === Number(m[3])
}

export class FakeApiD3 extends FakeApi {
  totalBudget: number | null = null
  categoryBudgets = new Map<number, number>()
  exportBody = '﻿日付,金額,カテゴリ,メモ\r\n'

  constructor() {
    super()
    const base = this.handle
    this.handle = async (url: string, init: RequestInit = {}) => {
      const u = new URL(url, 'http://test')
      const method = init.method ?? 'GET'
      const path = u.pathname
      if (init.body instanceof FormData) {
        this.calls.push({ method, path, query: u.searchParams, body: init.body })
        return this.csv(path, init.body)
      }
      if (path === '/api/csv/export') {
        this.calls.push({ method, path, query: u.searchParams, body: undefined })
        return new Response(this.exportBody, { status: 200, headers: { 'Content-Type': 'text/csv; charset=utf-8' } })
      }
      if (path === '/api/budgets' && method === 'GET') {
        this.calls.push({ method, path, query: u.searchParams, body: undefined })
        return json(200, this.settings())
      }
      if (path === '/api/budgets' && method === 'PUT') {
        const body = JSON.parse(String(init.body))
        this.calls.push({ method, path, query: u.searchParams, body })
        if (new Headers(init.headers).get('X-Kakeibo-Client') !== 'web') return json(403, { message: 'この操作は許可されていません' })
        const errors: Record<string, string> = {}
        const total = budgetAmount(body.total)
        if (typeof total === 'string') errors.total = total
        const cats: [number, number | null][] = []
        for (const [id, raw] of Object.entries(body.categories ?? {})) {
          const v = budgetAmount(raw)
          if (typeof v === 'string') errors[`categories.${id}`] = v
          else cats.push([Number(id), v])
        }
        if (Object.keys(errors).length) return json(422, { message: '入力内容を確認してください', errors })
        this.totalBudget = total as number | null
        for (const [id, v] of cats) {
          if (v === null) this.categoryBudgets.delete(id)
          else this.categoryBudgets.set(id, v)
        }
        return json(200, this.overview(u.searchParams.get('month') ?? ''))
      }
      if (path === '/api/budgets/overview') {
        this.calls.push({ method, path, query: u.searchParams, body: undefined })
        return json(200, this.overview(u.searchParams.get('month') ?? ''))
      }
      return base(url, init)
    }
  }

  private settings() {
    return {
      total: this.totalBudget,
      categories: [...this.categoryBudgets].sort((a, b) => a[0] - b[0])
        .map(([id, amount]) => ({ category_id: id, category_name: CATEGORIES.find((c) => c.id === id)!.name, amount })),
    }
  }

  private status(spent: number, budget: number) {
    const level = spent * 100 > budget * 100 ? 'over' : spent * 10 >= budget * 8 ? 'warning' : 'ok'
    return {
      spent, budget, level, percent: Math.floor((spent * 100) / budget), remaining: Math.max(budget - spent, 0),
      over: Math.max(spent - budget, 0), progress: Math.min(spent / budget, 1),
    }
  }

  private overview(month: string) {
    const rows = this.rows.filter((r) => r.date.startsWith(month))
    const spent = (id?: number) => rows.filter((r) => id === undefined || r.category_id === id).reduce((s, r) => s + r.amount, 0)
    return {
      month,
      total: this.totalBudget === null ? null : this.status(spent(), this.totalBudget),
      categories: this.settings().categories.map((c) => ({ category_id: c.category_id, category_name: c.category_name, status: this.status(spent(c.category_id), c.amount) })),
    }
  }

  /** CSV の取り込み(テスト用の簡易版): 日付,金額,カテゴリ,メモ */
  private async parse(form: FormData) {
    const text = await (form.get('file') as File).text()
    const lines = text.replace(/^﻿/, '').split(/\r?\n/).filter((l) => l.trim() !== '')
    const rows: { line: number; date: string; amount: number; category_id: number; category_name: string; memo: string; duplicate: boolean }[] = []
    const errors: { line: number; reasons: string[] }[] = []
    lines.slice(1).forEach((l, i) => {
      const [date = '', amount = '', category = '', memo = ''] = l.split(',')
      const line = i + 2
      const reasons: string[] = []
      if (!validDate(date)) reasons.push(`日付が正しくありません: ${date}`)
      if (!/^\d+$/.test(amount) || Number(amount) < 1) reasons.push(`金額が正しくありません: ${amount}`)
      const cat = CATEGORIES.find((c) => c.name === category)
      if (!cat) reasons.push(`存在しないカテゴリです: ${category}`)
      if (reasons.length) { errors.push({ line, reasons }); return }
      const duplicate = this.rows.some((r) => r.date === date && r.amount === Number(amount) && r.category_id === cat!.id && r.memo === memo)
      rows.push({ line, date, amount: Number(amount), category_id: cat!.id, category_name: cat!.name, memo, duplicate })
    })
    return { rows, errors }
  }

  private async csv(path: string, form: FormData): Promise<Response> {
    const { rows, errors } = await this.parse(form)
    const dups = rows.filter((r) => r.duplicate)
    if (path === '/api/csv/preview') {
      return json(200, {
        encoding: 'UTF-8', valid_count: rows.length, new_count: rows.length - dups.length, duplicate_count: dups.length,
        errors, head: rows.slice(0, 5), can_import: errors.length === 0,
      })
    }
    if (errors.length) return json(422, { message: '入力内容を確認してください', errors: { rows: 'エラーの行があるため取り込めません' } })
    const include = form.get('include_duplicates') === 'true'
    const targets = rows.filter((r) => include || !r.duplicate)
    for (const r of targets) this.add(r.date, r.amount, r.category_id, r.memo)
    return json(200, { added: targets.length, skipped_duplicates: rows.length - targets.length })
  }
}
