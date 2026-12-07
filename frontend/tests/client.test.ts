import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from '../src/api/client'
import { ApiRequestError } from '../src/api/errors'

type Call = { url: string; init: RequestInit }

function mockFetch(status: number, body: unknown) {
  const calls: Call[] = []
  vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit) => {
    calls.push({ url, init })
    return new Response(body === undefined ? null : JSON.stringify(body), {
      status, headers: { 'Content-Type': 'application/json' },
    })
  }))
  return calls
}

afterEach(() => vi.unstubAllGlobals())

describe('読み取り', () => {
  it('同一オリジンの /api に GET し、X-Kakeibo-Client は付けない', async () => {
    const calls = mockFetch(200, { month: '2026-12', total: 1, count: 1, previous_total: 0, difference: 1, change_rate: null })
    const data = await api.monthSummary({ year: 2026, month: 12 })
    expect(data.total).toBe(1)
    expect(calls[0]?.url).toBe('/api/reports/month-summary?month=2026-12')
    expect(calls[0]?.init.method).toBe('GET')
    expect(new Headers(calls[0]?.init.headers).has('X-Kakeibo-Client')).toBe(false)
  })
  it('trend は range を付ける', async () => {
    const calls = mockFetch(200, { range: 'all', category_ids: [], points: [], total_budget: null, budget_line: null })
    await api.trend('all')
    expect(calls[0]?.url).toBe('/api/reports/trend?range=all')
  })
})

describe('書き込み', () => {
  it('X-Kakeibo-Client: web を付け、金額は文字列のまま送る', async () => {
    const calls = mockFetch(201, { id: 1, date: '2026-12-01', amount: 1234, category_id: 1, category_name: '食費', memo: '' })
    await api.createExpense({ date: '2026-12-01', amount: '￥1,234', category_id: 1, memo: '' })
    const init = calls[0]!.init
    expect(init.method).toBe('POST')
    expect(new Headers(init.headers).get('X-Kakeibo-Client')).toBe('web')
    expect(new Headers(init.headers).get('Content-Type')).toBe('application/json')
    expect(JSON.parse(String(init.body)).amount).toBe('￥1,234')
  })
  it('予算の更新も同じ', async () => {
    const calls = mockFetch(200, { total: null, categories: [] })
    await api.updateBudgets({ total: '15,000', categories: { 1: '' } })
    expect(new Headers(calls[0]!.init.headers).get('X-Kakeibo-Client')).toBe('web')
    expect(JSON.parse(String(calls[0]!.init.body))).toEqual({ total: '15,000', categories: { 1: '' } })
  })
  it('削除', async () => {
    const calls = mockFetch(204, undefined)
    await api.deleteExpense(5)
    expect(calls[0]?.url).toBe('/api/expenses/5')
    expect(calls[0]?.init.method).toBe('DELETE')
    expect(new Headers(calls[0]!.init.headers).get('X-Kakeibo-Client')).toBe('web')
  })
})

describe('エラー', () => {
  it('422 は ApiRequestError(validation)になる', async () => {
    mockFetch(422, { message: '入力内容を確認してください', errors: { amount: '必須です' } })
    const err = await api.createExpense({ date: '', amount: '', category_id: 1, memo: '' }).catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiRequestError)
    expect((err as ApiRequestError).error).toMatchObject({ kind: 'validation', fields: { amount: '必須です' } })
  })
  it('通信できないときは network', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))
    const err = await api.categories().catch((e: unknown) => e)
    expect((err as ApiRequestError).error.kind).toBe('network')
  })
  it('中断(AbortError)はそのまま投げる', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new DOMException('aborted', 'AbortError') }))
    const err = await api.categories().catch((e: unknown) => e)
    expect(err).not.toBeInstanceOf(ApiRequestError)
    expect((err as DOMException).name).toBe('AbortError')
  })
})
