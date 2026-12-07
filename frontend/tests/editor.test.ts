import { afterEach, describe, expect, it, vi } from 'vitest'
import { useExpenseEditor } from '../src/composables/useExpenseEditor'
import { useDeleteFlow } from '../src/composables/useDeleteFlow'
import type { Expense } from '../src/api/types'

const expense: Expense = { id: 5, date: '2026-12-06', amount: 1234, category_id: 1, category_name: '食費', memo: 'ランチ' }
const input = { date: '2026-12-06', amount: '１２３４円', category_id: 1, memo: 'ランチ' }

function respond(status: number, body: unknown) {
  return new Response(body === undefined ? null : JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}
function mockFetch(...responses: Response[]) {
  const fn = vi.fn(async () => responses.shift() ?? respond(500, { message: 'x' }))
  vi.stubGlobal('fetch', fn)
  return fn
}
afterEach(() => vi.unstubAllGlobals())

describe('useExpenseEditor', () => {
  it('登録の成功: 閉じて、変換を含む通知', async () => {
    mockFetch(respond(201, expense))
    const onSaved = vi.fn()
    const ed = useExpenseEditor({ onSaved, onGone: vi.fn() })
    ed.openCreate()
    await ed.submit(input)
    expect(ed.open.value).toBe(false)
    expect(onSaved).toHaveBeenCalledWith('12/06 食費 ¥1,234 を登録しました(入力「１２３４円」→ ¥1,234 として保存)')
  })
  it('422: 項目別のエラーを持ち、開いたまま', async () => {
    mockFetch(respond(422, { message: '入力内容を確認してください', errors: { amount: '金額は1円以上で入力してください', body: '?' } }))
    const onSaved = vi.fn()
    const ed = useExpenseEditor({ onSaved, onGone: vi.fn() })
    ed.openCreate()
    await ed.submit({ ...input, amount: '０' })
    expect(ed.open.value).toBe(true)
    expect(ed.fieldErrors.value).toEqual({ amount: '金額は1円以上で入力してください' })
    expect(ed.formError.value).toContain('入力内容を確認してください')
    expect(ed.saving.value).toBe(false)
    expect(onSaved).not.toHaveBeenCalled()
  })
  it('404(既に削除されている): 閉じて onGone', async () => {
    mockFetch(respond(404, { message: '支出が見つかりません' }))
    const onGone = vi.fn()
    const ed = useExpenseEditor({ onSaved: vi.fn(), onGone })
    ed.openEdit(expense)
    await ed.submit(input)
    expect(ed.open.value).toBe(false)
    expect(onGone).toHaveBeenCalledOnce()
  })
  it('編集は PUT /api/expenses/{id}', async () => {
    const fetch = mockFetch(respond(200, expense))
    const ed = useExpenseEditor({ onSaved: vi.fn(), onGone: vi.fn() })
    ed.openEdit(expense)
    await ed.submit(input)
    expect(fetch.mock.calls[0]).toMatchObject(['/api/expenses/5', { method: 'PUT' }])
  })
  it('保存中は二重に送らない', async () => {
    let release!: () => void
    const fetch = vi.fn(() => new Promise<Response>((r) => { release = () => r(respond(201, expense)) }))
    vi.stubGlobal('fetch', fetch)
    const ed = useExpenseEditor({ onSaved: vi.fn(), onGone: vi.fn() })
    ed.openCreate()
    const first = ed.submit(input)
    expect(ed.saving.value).toBe(true)
    await ed.submit(input)
    await ed.submit(input)
    release()
    await first
    expect(fetch).toHaveBeenCalledTimes(1)
    expect(ed.saving.value).toBe(false)
  })
  it('サーバーのエラー(500)は、ダイアログに表示して開いたまま', async () => {
    mockFetch(respond(500, { message: 'データベースの処理に失敗しました。変更は保存されていません。' }))
    const ed = useExpenseEditor({ onSaved: vi.fn(), onGone: vi.fn() })
    ed.openCreate()
    await ed.submit(input)
    expect(ed.open.value).toBe(true)
    expect(ed.formError.value).toContain('データベースの処理に失敗しました')
  })
  it('開き直すとエラーは消える', async () => {
    mockFetch(respond(422, { message: 'm', errors: { amount: 'x' } }))
    const ed = useExpenseEditor({ onSaved: vi.fn(), onGone: vi.fn() })
    ed.openCreate()
    await ed.submit(input)
    ed.close()
    ed.openCreate()
    expect(ed.fieldErrors.value).toEqual({})
    expect(ed.formError.value).toBe('')
  })
})

describe('useDeleteFlow', () => {
  const rows = [expense, { ...expense, id: 8 }]
  it('POST /api/expenses/bulk-delete で、対象の ID だけを送る', async () => {
    const fetch = mockFetch(respond(200, { deleted: 2 }))
    const onDeleted = vi.fn()
    const flow = useDeleteFlow({ onDeleted })
    flow.openFor(rows)
    expect(flow.targets.value.map((r) => r.id)).toEqual([5, 8])
    await flow.confirm()
    expect(fetch.mock.calls[0]).toMatchObject(['/api/expenses/bulk-delete', { method: 'POST', body: '{"ids":[5,8]}' }])
    expect(flow.open.value).toBe(false)
    expect(onDeleted).toHaveBeenCalledWith('2件を削除しました')
  })
  it('失敗したら、エラーを表示して開いたまま', async () => {
    mockFetch(respond(500, { message: 'データベースの処理に失敗しました。変更は保存されていません。' }))
    const onDeleted = vi.fn()
    const flow = useDeleteFlow({ onDeleted })
    flow.openFor(rows)
    await flow.confirm()
    expect(flow.open.value).toBe(true)
    expect(flow.error.value).toContain('変更は保存されていません')
    expect(flow.deleting.value).toBe(false)
    expect(onDeleted).not.toHaveBeenCalled()
  })
  it('削除中は二重に送らない', async () => {
    let release!: () => void
    const fetch = vi.fn(() => new Promise<Response>((r) => { release = () => r(respond(200, { deleted: 2 })) }))
    vi.stubGlobal('fetch', fetch)
    const flow = useDeleteFlow({ onDeleted: vi.fn() })
    flow.openFor(rows)
    const first = flow.confirm()
    await flow.confirm()
    release()
    await first
    expect(fetch).toHaveBeenCalledTimes(1)
  })
  it('対象が0件なら開かない', () => {
    const flow = useDeleteFlow({ onDeleted: vi.fn() })
    flow.openFor([])
    expect(flow.open.value).toBe(false)
  })
})
