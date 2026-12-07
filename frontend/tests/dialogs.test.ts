import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ExpenseFormDialog from '../src/components/ExpenseFormDialog.vue'
import DeleteDialog from '../src/components/DeleteDialog.vue'
import { CATEGORIES } from './fakeApi'
import type { Expense } from '../src/api/types'

const NASTY = '<script>alert(1)</script><b>テスト</b>'
const expense: Expense = { id: 5, date: '2026-12-03', amount: 800, category_id: 3, category_name: '交通費', memo: NASTY }
const base = { open: true, categories: CATEGORIES, today: '2026-12-07', saving: false, fieldErrors: {}, formError: '' }

describe('ExpenseFormDialog', () => {
  it('登録: 既定の日付は今日、金額は空のテキスト入力', () => {
    const w = mount(ExpenseFormDialog, { props: { ...base, mode: 'create', initial: null } })
    expect((w.get('input[name="date"]').element as HTMLInputElement).value).toBe('2026-12-07')
    const amount = w.get('input[name="amount"]')
    expect(amount.attributes('type')).toBe('text')
    expect((amount.element as HTMLInputElement).value).toBe('')
    expect(w.get('h2').text()).toBe('支出を登録')
  })
  it('編集: 初期値のメモは、文字のまま入る', () => {
    const w = mount(ExpenseFormDialog, { props: { ...base, mode: 'edit', initial: expense } })
    expect((w.get('input[name="memo"]').element as HTMLInputElement).value).toBe(NASTY)
    expect((w.get('input[name="amount"]').element as HTMLInputElement).value).toBe('800')
    expect((w.get('select[name="category_id"]').element as HTMLSelectElement).value).toBe('3')
    expect(w.find('b').exists()).toBe(false)
    expect(w.find('dialog script').exists()).toBe(false)
  })
  it('入力した金額は、文字列のまま送る', async () => {
    const w = mount(ExpenseFormDialog, { props: { ...base, mode: 'create', initial: null } })
    await w.get('input[name="amount"]').setValue('１２３４円')
    await w.get('input[name="memo"]').setValue(NASTY)
    await w.get('form').trigger('submit')
    expect(w.emitted('submit')![0]).toEqual([{ date: '2026-12-07', amount: '１２３４円', category_id: 1, memo: NASTY }])
  })
  it('422 の項目別エラーを、該当の入力欄の近くに表示する', () => {
    const w = mount(ExpenseFormDialog, {
      props: { ...base, mode: 'create', initial: null, fieldErrors: { amount: '金額は1円以上で入力してください', date: '日付が正しくありません' }, formError: '入力内容を確認してください' },
    })
    const amount = w.get('input[name="amount"]')
    expect(amount.attributes('aria-invalid')).toBe('true')
    const errorId = amount.attributes('aria-describedby')!
    expect(w.get(`#${errorId}`).text()).toBe('金額は1円以上で入力してください')
    // 金額の欄と同じまとまり(field)の中にある
    expect(w.get('[data-field="amount"]').text()).toContain('金額は1円以上で入力してください')
    expect(w.get('[data-field="date"]').text()).toContain('日付が正しくありません')
    expect(w.get('[data-field="memo"]').find('.field-error').exists()).toBe(false)
    expect(w.get('[role="alert"]').text()).toContain('入力内容を確認してください')
  })
  it('保存中は、ボタンを無効にし、送信しない', async () => {
    const w = mount(ExpenseFormDialog, { props: { ...base, mode: 'create', initial: null, saving: true } })
    expect(w.get('[data-test="save"]').attributes('disabled')).toBeDefined()
    expect(w.get('[data-test="save"]').text()).toContain('保存中')
    await w.get('form').trigger('submit')
    expect(w.emitted('submit')).toBeUndefined()
  })
})

describe('DeleteDialog', () => {
  it('件数と、各行の内容(日付・カテゴリ・金額・メモ)を文字のまま表示する', () => {
    const second = { ...expense, id: 6, date: '2026-12-01', amount: 1200, category_id: 1, category_name: '食費', memo: 'ランチ' }
    const w = mount(DeleteDialog, { props: { open: true, targets: [expense, second], colors: new Map(), deleting: false, error: '' } })
    expect(w.text()).toContain('2件')
    const rows = w.findAll('[data-test="delete-target"]')
    expect(rows).toHaveLength(2)
    expect(rows[0]!.text()).toContain('2026/12/03')
    expect(rows[0]!.text()).toContain('交通費')
    expect(rows[0]!.text()).toContain('¥800')
    expect(rows[0]!.get('.memo').text()).toBe(NASTY)
    expect(w.find('b').exists()).toBe(false)
    expect(w.find('td script').exists()).toBe(false)
  })
  it('失敗のエラーを表示する。削除中はボタンを無効にする', () => {
    const w = mount(DeleteDialog, { props: { open: true, targets: [expense], colors: new Map(), deleting: true, error: '変更は保存されていません' } })
    expect(w.get('[role="alert"]').text()).toContain('変更は保存されていません')
    expect(w.get('[data-test="confirm-delete"]').attributes('disabled')).toBeDefined()
  })
})
