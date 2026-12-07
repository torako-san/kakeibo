// 画面全体(App)で、予算の設定・CSV の書き出し・取り込みの流れを確かめる
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { type VueWrapper, flushPromises, mount } from '@vue/test-utils'
import App from '../src/App.vue'
import { FakeApiD3 } from './fakeApiD3'

const NASTY = '<script>alert(1)</script><b>テスト</b>'
let api: FakeApiD3
let w: VueWrapper
let ids: { a: number; b: number; c: number }

async function settle() {
  await vi.advanceTimersByTimeAsync(600)
  await flushPromises()
}
const button = (name: string) => w.get(`[data-test="${name}"]`)
const rowIds = () => w.findAll('tr[data-test="expense-row"]').map((r) => Number(r.attributes('data-id')))
const checkedIds = () => w.findAll('input[data-test="select-row"]').filter((c) => (c.element as HTMLInputElement).checked).length
const budgetDialog = () => w.get('[data-test="budget-dialog"]')
const importDialog = () => w.get('[data-test="import-dialog"]')

async function chooseFile(text: string, name = 'data.csv') {
  const input = importDialog().get('input[type="file"]')
  Object.defineProperty(input.element, 'files', { value: [new File([text], name, { type: 'text/csv' })], configurable: true })
  await input.trigger('change')
  await settle()
}

beforeEach(async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'Date'], now: new Date(2026, 11, 7, 10, 0) })
  api = new FakeApiD3().install()
  ids = {
    a: api.add('2026-12-06', 1200, 1, 'ランチ'),
    b: api.add('2026-12-05', 9000, 7, '映画'),
    c: api.add('2026-12-04', 800, 3, '電車'),
  }
  api.add('2026-11-10', 5000, 1, '先月')
  w = mount(App, { attachTo: document.body, global: { stubs: { EChart: true } } })
  await settle()
})
afterEach(() => {
  w.unmount()
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('予算の設定', () => {
  it('全体と2つのカテゴリを設定 → 予算の表示が更新され、変換を通知する', async () => {
    expect(w.text()).toContain('カテゴリ別の予算は未設定です')
    await button('open-budget').trigger('click')
    await settle()
    await budgetDialog().get('input[name="total"]').setValue('１５，０００')
    await budgetDialog().get('input[name="category-1"]').setValue('1000')
    await budgetDialog().get('input[name="category-3"]').setValue('¥2,000')
    await budgetDialog().get('form').trigger('submit')
    await settle()
    expect(api.totalBudget).toBe(15000)
    expect([...api.categoryBudgets]).toEqual([[1, 1000], [3, 2000]])
    expect(budgetDialog().attributes('open')).toBeUndefined()
    expect(w.get('[data-test="notice"]').text()).toContain('予算を保存しました(全体: 入力「１５，０００」→ ¥15,000 として保存、交通費: 入力「¥2,000」→ ¥2,000 として保存)')
    expect(w.get('.total-budget').text()).toContain('¥11,000 / ¥15,000')
    const names = w.findAll('.budget-row .budget-name').map((n) => n.text())
    expect(names).toContain('食費')
    expect(names).toContain('交通費')
  })
  it('空欄にした項目は削除される', async () => {
    api.totalBudget = 15000
    api.categoryBudgets.set(1, 1000)
    api.categoryBudgets.set(3, 2000)
    w.unmount()
    w = mount(App, { attachTo: document.body, global: { stubs: { EChart: true } } })
    await settle()
    await button('open-budget').trigger('click')
    await settle()
    expect((budgetDialog().get('input[name="category-1"]').element as HTMLInputElement).value).toBe('1000')
    await budgetDialog().get('input[name="category-1"]').setValue('')
    await budgetDialog().get('form').trigger('submit')
    await settle()
    expect([...api.categoryBudgets]).toEqual([[3, 2000]])
    expect(w.findAll('.budget-row .budget-name').map((n) => n.text())).not.toContain('食費')
  })
  it('「0」「abc」「ー100」は項目ごとにエラー。何も保存されず、ダイアログは開いたまま', async () => {
    await button('open-budget').trigger('click')
    await settle()
    await budgetDialog().get('input[name="total"]').setValue('0')
    await budgetDialog().get('input[name="category-1"]').setValue('abc')
    await budgetDialog().get('input[name="category-3"]').setValue('ー100')
    await budgetDialog().get('input[name="category-7"]').setValue('5000')
    await budgetDialog().get('form').trigger('submit')
    await settle()
    expect(budgetDialog().attributes('open')).toBeDefined()
    expect(budgetDialog().get('[data-field="total"] .field-error').text()).toBe('金額は1円以上で入力してください')
    expect(budgetDialog().get('[data-field="categories.1"] .field-error').text()).toBe('金額は数字で入力してください')
    expect(budgetDialog().get('[data-field="categories.3"] .field-error').text()).toBe('マイナスの金額は入力できません')
    expect(api.totalBudget).toBeNull()
    expect(api.categoryBudgets.size).toBe(0)
  })
})

describe('CSV の書き出し', () => {
  it('表示中の明細(絞り込み条件)と全件', async () => {
    URL.createObjectURL = vi.fn(() => 'blob:x')
    URL.revokeObjectURL = vi.fn()
    const names: string[] = []
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) { names.push(this.download) })
    await w.get('[data-test="category-chip"][data-id="3"]').trigger('click')
    await settle()
    expect(w.get('[data-test="csv-card"]').text()).toContain('表示中の明細(1件)')
    await button('download-csv').trigger('click')
    await settle()
    let call = api.calls.filter((c) => c.path === '/api/csv/export').at(-1)!
    expect(call.query.getAll('category_ids')).toEqual(['3'])
    expect(call.query.get('start')).toBe('2026-12-01')
    expect(call.query.has('limit')).toBe(false)
    await w.get('input[type="radio"][value="all"]').setValue(true)
    await button('download-csv').trigger('click')
    await settle()
    call = api.calls.filter((c) => c.path === '/api/csv/export').at(-1)!
    expect([...call.query.keys()]).toEqual([])
    expect(names).toEqual(['kakeibo-20261207.csv', 'kakeibo-20261207.csv'])
    expect(URL.revokeObjectURL).toHaveBeenCalledTimes(2)
  })
})

describe('CSV の取り込み', () => {
  it('プレビュー → 取り込み。成功したら件数を通知し、選択を空にして読み直す', async () => {
    await w.get(`tr[data-id="${ids.a}"] input[data-test="select-row"]`).setValue(true)
    await w.get(`tr[data-id="${ids.b}"] input[data-test="select-row"]`).setValue(true)
    await button('open-import').trigger('click')
    await chooseFile(`日付,金額,カテゴリ,メモ\n2026-12-07,450,食費,${NASTY}\n2026-12-06,1200,食費,ランチ\n`)
    expect(importDialog().get('[data-test="count-import"]').text()).toContain('1件')
    expect(importDialog().get('[data-test="count-duplicate"]').text()).toContain('1件')
    expect(importDialog().findAll('[data-test="preview-row"]')[0]!.get('.memo').text()).toBe(NASTY)
    expect(importDialog().find('b').exists()).toBe(false)
    await button('run-import').trigger('click')
    await settle()
    expect(importDialog().attributes('open')).toBeUndefined()
    expect(w.get('[data-test="notice"]').text()).toContain('1件を取り込みました(重複 1件は取り込んでいません)')
    expect(checkedIds()).toBe(0)
    expect(rowIds()).toHaveLength(4)
    expect(w.get(`tr[data-id="${rowIds()[0]}"] .memo`).text()).toBe(NASTY)
    expect(w.find('tbody b').exists()).toBe(false)
  })
  it('重複を取り込むチェックを入れると、重複行も取り込む', async () => {
    await button('open-import').trigger('click')
    await chooseFile('日付,金額,カテゴリ,メモ\n2026-12-06,1200,食費,ランチ\n')
    expect(button('run-import').attributes('disabled')).toBeDefined() // 取り込む行が0件
    await importDialog().get('input[data-test="include-duplicates"]').setValue(true)
    expect(button('run-import').attributes('disabled')).toBeUndefined()
    await button('run-import').trigger('click')
    await settle()
    expect(api.writes().find((c) => c.path === '/api/csv/import')!.body).toBeInstanceOf(FormData)
    expect(w.get('[data-test="notice"]').text()).toContain('1件を取り込みました')
    expect(api.rows.filter((r) => r.memo === 'ランチ')).toHaveLength(2)
  })
  it('エラー行(存在しないカテゴリ・不正な日付・金額)があると取り込めない', async () => {
    await button('open-import').trigger('click')
    await chooseFile('日付,金額,カテゴリ,メモ\n2026-12-07,100,食費,ok\n2026-13-45,100,食費,x\n2026-12-07,abc,食費,y\n2026-12-07,100,<b>謎</b>,z\n')
    const errors = importDialog().findAll('[data-test="error-row"]')
    expect(errors).toHaveLength(3)
    expect(errors[2]!.text()).toContain('存在しないカテゴリです: <b>謎</b>')
    expect(importDialog().find('b').exists()).toBe(false)
    expect(button('run-import').attributes('disabled')).toBeDefined()
    await button('run-import').trigger('click')
    await settle()
    expect(api.writes().some((c) => c.path === '/api/csv/import')).toBe(false)
  })
  it('5MB を超えるファイルは、送らずに案内する', async () => {
    await button('open-import').trigger('click')
    const input = importDialog().get('input[type="file"]')
    const big = new File(['x'], 'big.csv')
    Object.defineProperty(big, 'size', { value: 6 * 1024 * 1024 })
    Object.defineProperty(input.element, 'files', { value: [big], configurable: true })
    await input.trigger('change')
    await settle()
    expect(importDialog().get('[role="alert"]').text()).toContain('5MB')
    expect(api.writes()).toEqual([])
  })
})
