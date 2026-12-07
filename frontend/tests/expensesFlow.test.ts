// 画面全体(App)を、メモリ上の API(fakeApi)で動かし、明細の選択・削除・登録・編集の流れを確かめる
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { type VueWrapper, flushPromises, mount } from '@vue/test-utils'
import App from '../src/App.vue'
import { FakeApi } from './fakeApi'

const NASTY = '<script>alert(1)</script><b>テスト</b>'
let api: FakeApi
let w: VueWrapper
let ids: Record<'a' | 'b' | 'c' | 'd' | 'e' | 'old', number>

async function settle() {
  await vi.advanceTimersByTimeAsync(600) // 絞り込みのデバウンスを待つ
  await flushPromises()
}

async function start() {
  w = mount(App, { attachTo: document.body, global: { stubs: { EChart: true } } })
  await settle()
}

const rowIds = () => w.findAll('tr[data-test="expense-row"]').map((r) => Number(r.attributes('data-id')))
const checkbox = (id: number) => w.get(`tr[data-id="${id}"] input[data-test="select-row"]`)
const checkedIds = () => w.findAll('input[data-test="select-row"]')
  .filter((c) => (c.element as HTMLInputElement).checked)
  .map((c) => Number(c.element.closest('tr')!.getAttribute('data-id')))
const button = (name: string) => w.get(`[data-test="${name}"]`)
const isDisabled = (name: string) => button(name).attributes('disabled') !== undefined

async function select(...targets: number[]) {
  for (const id of targets) await checkbox(id).setValue(true)
}
async function deleteSelected() {
  await button('delete').trigger('click')
  const dialog = w.get('[data-test="delete-dialog"]')
  const shown = dialog.findAll('[data-test="delete-target"]').map((r) => Number(r.attributes('data-id')))
  await button('confirm-delete').trigger('click')
  await settle()
  return shown
}
const bulkDeleteBodies = () => api.calls.filter((c) => c.path === '/api/expenses/bulk-delete').map((c) => c.body)

beforeEach(async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'], now: new Date(2026, 11, 7, 10, 0) })
  api = new FakeApi().install()
  ids = {
    a: api.add('2026-12-06', 1200, 1, 'ランチ'),
    b: api.add('2026-12-05', 9000, 7, '映画'),
    c: api.add('2026-12-04', 800, 3, NASTY),
    d: api.add('2026-12-03', 3400, 2, '洗剤'),
    e: api.add('2026-12-02', 500, 3, '電車'),
    old: api.add('2026-11-10', 5000, 1, '先月'),
  }
  await start()
})
afterEach(() => {
  w.unmount()
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('一覧', () => {
  it('月ナビの月を既定の期間にし、日付の新しい順に表示する', () => {
    expect(rowIds()).toEqual([ids.a, ids.b, ids.c, ids.d, ids.e])
    expect(button('total-count').text()).toContain('5件')
    expect((w.get('input[data-test="start"]').element as HTMLInputElement).value).toBe('2026-12-01')
    expect((w.get('input[data-test="end"]').element as HTMLInputElement).value).toBe('2026-12-31')
  })
  it('金額は右寄せの「¥1,234」、カテゴリは色つきのタグ', () => {
    const row = w.get(`tr[data-id="${ids.b}"]`)
    expect(row.get('.amount').text()).toBe('¥9,000')
    expect(row.get('.tag').text()).toBe('娯楽')
    expect(row.get('.tag').attributes('style')).toContain('background')
  })
  it('<script> や <b> を含むメモは、文字のまま表示する', () => {
    const memo = w.get(`tr[data-id="${ids.c}"] .memo`)
    expect(memo.text()).toBe(NASTY)
    expect(w.find('tbody b').exists()).toBe(false)
    expect(w.find('tbody script').exists()).toBe(false)
  })
  it('キーワードはデバウンスしてから API を呼ぶ', async () => {
    const before = api.calls.filter((c) => c.path === '/api/expenses').length
    const input = w.get('input[data-test="keyword"]')
    await input.setValue('ラ')
    await input.setValue('ラン')
    await input.setValue('ランチ')
    await vi.advanceTimersByTimeAsync(100)
    expect(api.calls.filter((c) => c.path === '/api/expenses').length).toBe(before)
    await settle()
    const listCalls = api.calls.filter((c) => c.path === '/api/expenses')
    expect(listCalls.length).toBe(before + 1)
    expect(listCalls.at(-1)!.query.get('keyword')).toBe('ランチ')
    expect(rowIds()).toEqual([ids.a])
  })
  it('カテゴリの複数選択', async () => {
    await w.get('[data-test="category-chip"][data-id="3"]').trigger('click')
    await w.get('[data-test="category-chip"][data-id="7"]').trigger('click')
    await settle()
    expect(api.calls.filter((c) => c.path === '/api/expenses').at(-1)!.query.getAll('category_ids')).toEqual(['3', '7'])
    expect(rowIds()).toEqual([ids.b, ids.c, ids.e])
  })
  it('月を変えると、期間がその月になる', async () => {
    await w.get('button[aria-label="前月"]').trigger('click')
    await settle()
    expect(rowIds()).toEqual([ids.old])
    expect((w.get('input[data-test="start"]').element as HTMLInputElement).value).toBe('2026-11-01')
  })
  it('0件の表示', async () => {
    await w.get('input[data-test="keyword"]').setValue('存在しない')
    await settle()
    expect(rowIds()).toEqual([])
    expect(w.get('[data-test="expenses-empty"]').text()).toContain('条件に合う支出はありません')
  })
})

describe('選択と削除', () => {
  it('連続した3行を選んで削除 → 削除後、どの行にもチェックが付いていない', async () => {
    await select(ids.a, ids.b, ids.c)
    expect(checkedIds()).toEqual([ids.a, ids.b, ids.c])
    const shown = await deleteSelected()
    expect(shown).toEqual([ids.a, ids.b, ids.c])
    expect(bulkDeleteBodies()).toEqual([{ ids: [ids.a, ids.b, ids.c] }])
    expect(rowIds()).toEqual([ids.d, ids.e])
    expect(checkedIds()).toEqual([])
    expect(w.get('[data-test="notice"]').text()).toContain('3件を削除しました')
  })
  it('離れた2行を選んで削除', async () => {
    await select(ids.a, ids.d)
    const shown = await deleteSelected()
    expect(shown).toEqual([ids.a, ids.d])
    expect(rowIds()).toEqual([ids.b, ids.c, ids.e])
    expect(checkedIds()).toEqual([])
  })
  it('全行を選んで削除(見出しのチェックボックス)', async () => {
    await w.get('input[data-test="select-all-visible"]').setValue(true)
    expect(checkedIds()).toEqual([ids.a, ids.b, ids.c, ids.d, ids.e])
    const shown = await deleteSelected()
    expect(shown).toHaveLength(5)
    expect(rowIds()).toEqual([])
    expect(checkedIds()).toEqual([])
    expect(api.rows.map((r) => r.id)).toEqual([ids.old]) // 別の月は消えない
  })
  it('一括選択と選択解除', async () => {
    await button('select-all').trigger('click')
    expect(checkedIds()).toHaveLength(5)
    await button('clear-selection').trigger('click')
    expect(checkedIds()).toEqual([])
  })
  it('3行を選び、絞り込みで1行を隠す → 削除の確認に、隠れた行が含まれない', async () => {
    await select(ids.a, ids.c, ids.e)
    await w.get('[data-test="category-chip"][data-id="3"]').trigger('click') // 交通費だけ(a は食費)
    await settle()
    expect(rowIds()).toEqual([ids.c, ids.e])
    expect(checkedIds()).toEqual([ids.c, ids.e])
    const shown = await deleteSelected()
    expect(shown).toEqual([ids.c, ids.e])
    expect(bulkDeleteBodies()).toEqual([{ ids: [ids.c, ids.e] }])
    expect(api.rows.some((r) => r.id === ids.a)).toBe(true)
  })
  it('絞り込みを戻しても、隠れていた行は選択されていない', async () => {
    await select(ids.a, ids.c)
    await w.get('input[data-test="keyword"]').setValue('電車')
    await settle()
    await w.get('input[data-test="keyword"]').setValue('')
    await settle()
    expect(rowIds()).toHaveLength(5)
    expect(checkedIds()).toEqual([])
  })
  it('ページを変えると、前のページの選択は外れる', async () => {
    for (let i = 0; i < 25; i++) api.add('2026-12-01', 100 + i, 10, `まとめ${i}`)
    await w.get('input[data-test="keyword"]').setValue('まとめ')
    await settle()
    expect(rowIds()).toHaveLength(20)
    expect(button('total-count').text()).toContain('25件')
    const first = rowIds()[0]!
    await select(first)
    await button('next-page').trigger('click')
    await settle()
    expect(rowIds()).toHaveLength(5)
    expect(api.calls.filter((c) => c.path === '/api/expenses').at(-1)!.query.get('offset')).toBe('20')
    await button('prev-page').trigger('click')
    await settle()
    expect(checkedIds()).toEqual([])
    expect(isDisabled('delete')).toBe(true)
  })
  it('月を変えると、選択は外れる', async () => {
    await select(ids.a)
    await w.get('button[aria-label="前月"]').trigger('click')
    await settle()
    await w.get('button[aria-label="次月"]').trigger('click')
    await settle()
    expect(checkedIds()).toEqual([])
  })
  it('削除に失敗したら、1件も消えず、エラーを出してダイアログを開いたまま', async () => {
    api.failDelete = true
    await select(ids.a, ids.b)
    await button('delete').trigger('click')
    await button('confirm-delete').trigger('click')
    await settle()
    const dialog = w.get('[data-test="delete-dialog"]')
    expect(dialog.attributes('open')).toBeDefined()
    expect(dialog.get('[role="alert"]').text()).toContain('変更は保存されていません')
    expect(api.rows).toHaveLength(6)
    expect(checkedIds()).toEqual([ids.a, ids.b])
  })
  it('削除の確認で、<b> を含むメモが文字のまま表示される', async () => {
    await select(ids.c)
    await button('delete').trigger('click')
    const target = w.get('[data-test="delete-dialog"] [data-test="delete-target"]')
    expect(target.get('.memo').text()).toBe(NASTY)
    expect(w.find('[data-test="delete-dialog"] b').exists()).toBe(false)
  })
  it('編集ボタンは、ちょうど1件を選択したときだけ有効', async () => {
    expect(isDisabled('edit')).toBe(true)
    await select(ids.a)
    expect(isDisabled('edit')).toBe(false)
    await select(ids.b)
    expect(isDisabled('edit')).toBe(true)
    expect(isDisabled('delete')).toBe(false)
  })
})

describe('登録・編集', () => {
  it('登録の成功後、選択は空になり、変換を通知する', async () => {
    await select(ids.a, ids.b)
    await button('add').trigger('click')
    const dialog = w.get('[data-test="expense-dialog"]')
    expect((dialog.get('input[name="date"]').element as HTMLInputElement).value).toBe('2026-12-07')
    await dialog.get('input[name="amount"]').setValue('１２３４円')
    await dialog.get('input[name="memo"]').setValue('<b>テスト</b>')
    await dialog.get('form').trigger('submit')
    await settle()
    const post = api.writes().find((c) => c.path === '/api/expenses')!
    expect(post.body).toMatchObject({ amount: '１２３４円', memo: '<b>テスト</b>' })
    expect(w.get('[data-test="notice"]').text()).toContain('12/07 食費 ¥1,234 を登録しました(入力「１２３４円」→ ¥1,234 として保存)')
    expect(checkedIds()).toEqual([])
    const added = api.rows.at(-1)!.id
    expect(rowIds()[0]).toBe(added)
    expect(w.get(`tr[data-id="${added}"] .memo`).text()).toBe('<b>テスト</b>')
    expect(w.find('tbody b').exists()).toBe(false)
    expect(w.get('[data-test="expense-dialog"]').attributes('open')).toBeUndefined()
  })
  it('422 は該当の入力欄の近くに表示し、ダイアログは開いたまま', async () => {
    await button('add').trigger('click')
    const dialog = w.get('[data-test="expense-dialog"]')
    await dialog.get('input[name="amount"]').setValue('abc')
    await dialog.get('form').trigger('submit')
    await settle()
    expect(dialog.attributes('open')).toBeDefined()
    expect(dialog.get('[data-field="amount"] .field-error').text()).toBe('金額は数字で入力してください')
    expect(api.rows).toHaveLength(6)
  })
  it('編集の成功後、選択は空になり、一覧が更新される', async () => {
    await select(ids.b)
    await button('edit').trigger('click')
    const dialog = w.get('[data-test="expense-dialog"]')
    expect((dialog.get('input[name="amount"]').element as HTMLInputElement).value).toBe('9000')
    await dialog.get('input[name="amount"]').setValue('9,500')
    await dialog.get('form').trigger('submit')
    await settle()
    expect(w.get(`tr[data-id="${ids.b}"] .amount`).text()).toBe('¥9,500')
    expect(w.get('[data-test="notice"]').text()).toContain('12/05 娯楽 ¥9,500 に更新しました(入力「9,500」→ ¥9,500 として保存)')
    expect(checkedIds()).toEqual([])
  })
  it('編集ダイアログの初期値で、<b> を含むメモが文字のまま入る', async () => {
    await select(ids.c)
    await button('edit').trigger('click')
    expect((w.get('[data-test="expense-dialog"] input[name="memo"]').element as HTMLInputElement).value).toBe(NASTY)
  })
  it('既に削除された支出を保存(404) → 閉じて、その旨を表示し、一覧を更新する', async () => {
    await select(ids.b)
    await button('edit').trigger('click')
    api.rows = api.rows.filter((r) => r.id !== ids.b) // 別のタブから削除された
    await w.get('[data-test="expense-dialog"] form').trigger('submit')
    await settle()
    expect(w.get('[data-test="expense-dialog"]').attributes('open')).toBeUndefined()
    expect(w.get('[data-test="notice"]').text()).toContain('この明細は既に削除されています。編集内容は保存されませんでした。')
    expect(rowIds()).not.toContain(ids.b)
    expect(checkedIds()).toEqual([])
  })
})
