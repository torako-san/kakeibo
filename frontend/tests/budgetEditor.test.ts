import { afterEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { useBudgetEditor } from '../src/composables/useBudgetEditor'

const categories = ref([{ id: 1, name: '食費' }, { id: 3, name: '交通費' }])
const month = ref({ year: 2026, month: 12 })
const settings = { total: 15000, categories: [{ category_id: 3, category_name: '交通費', amount: 1000 }] }
const ok = (budget: number) => ({ spent: 0, budget, level: 'ok', percent: 0, remaining: budget, over: 0, progress: 0 })
const overview = { month: '2026-12', total: ok(20000), categories: [] }

function respond(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}
function mockFetch(...responses: Response[]) {
  const fn = vi.fn(async (_url: string, _init?: RequestInit) => responses.shift() ?? respond(500, { message: 'x' }))
  vi.stubGlobal('fetch', fn)
  return fn
}
afterEach(() => vi.unstubAllGlobals())

async function opened(...responses: Response[]) {
  const fetch = mockFetch(respond(200, settings), ...responses)
  const onSaved = vi.fn()
  const ed = useBudgetEditor({ month, categories, onSaved })
  await ed.openDialog()
  return { ed, fetch, onSaved }
}

describe('useBudgetEditor', () => {
  it('開くと、いまの設定を読み込んで入力欄にする', async () => {
    const { ed, fetch } = await opened()
    expect(fetch.mock.calls[0]![0]).toBe('/api/budgets')
    expect(ed.open.value).toBe(true)
    expect(ed.status.value).toBe('ready')
    expect(ed.draft.total).toBe('15000')
    expect(ed.draft.categories).toEqual({ 1: '', 3: '1000' })
  })
  it('空欄は、そのまま空で送る(=予算の削除)。金額は文字列のまま。X-Kakeibo-Client を付ける', async () => {
    const { ed, fetch, onSaved } = await opened(respond(200, overview))
    ed.draft.total = '２０，０００'
    ed.draft.categories[3] = ''
    await ed.submit()
    const [url, init] = fetch.mock.calls[1]!
    expect(url).toBe('/api/budgets?month=2026-12')
    expect(init!.method).toBe('PUT')
    expect(new Headers(init!.headers).get('X-Kakeibo-Client')).toBe('web')
    expect(JSON.parse(String(init!.body))).toEqual({ total: '２０，０００', categories: { 1: '', 3: '' } })
    expect(ed.open.value).toBe(false)
    expect(onSaved).toHaveBeenCalledWith('予算を保存しました(全体: 入力「２０，０００」→ ¥20,000 として保存)')
  })
  it('422: 項目別のエラーを持ち、開いたまま。入力は残す', async () => {
    const { ed, onSaved } = await opened(respond(422, {
      message: '入力内容を確認してください',
      errors: { total: '金額は1円以上で入力してください', 'categories.3': 'マイナスの金額は入力できません' },
    }))
    ed.draft.total = '0'
    ed.draft.categories[3] = 'ー100'
    await ed.submit()
    expect(ed.open.value).toBe(true)
    expect(ed.fieldErrors.value).toEqual({ total: '金額は1円以上で入力してください', 'categories.3': 'マイナスの金額は入力できません' })
    expect(ed.formError.value).toContain('何も保存していません')
    expect(ed.draft.total).toBe('0')
    expect(onSaved).not.toHaveBeenCalled()
  })
  it('保存中は二重に送らない', async () => {
    let release!: () => void
    const fetch = mockFetch(respond(200, settings))
    const onSaved = vi.fn()
    const ed = useBudgetEditor({ month, categories, onSaved })
    await ed.openDialog()
    fetch.mockImplementationOnce(() => new Promise((r) => { release = () => r(respond(200, overview)) }))
    const first = ed.submit()
    expect(ed.saving.value).toBe(true)
    await ed.submit()
    release()
    await first
    expect(fetch).toHaveBeenCalledTimes(2)
    expect(onSaved).toHaveBeenCalledOnce()
    expect(ed.saving.value).toBe(false)
  })
  it('設定を読み込めないときは、エラーを表示して保存させない', async () => {
    const fetch = mockFetch(respond(500, { message: 'サーバーでエラーが発生しました' }))
    const ed = useBudgetEditor({ month, categories, onSaved: vi.fn() })
    await ed.openDialog()
    expect(ed.status.value).toBe('error')
    await ed.submit()
    expect(fetch).toHaveBeenCalledTimes(1)
  })
})
