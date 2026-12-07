import { describe, expect, it } from 'vitest'
import { budgetFieldKey, budgetSavedMessage, draftFromSettings, toBudgetInput } from '../src/lib/budgetForm'
import type { BudgetOverview } from '../src/api/types'

const categories = [{ id: 1, name: '食費' }, { id: 3, name: '交通費' }, { id: 7, name: '娯楽' }]

function status(budget: number) {
  return { spent: 0, budget, level: 'ok' as const, percent: 0, remaining: budget, over: 0, progress: 0 }
}

describe('draftFromSettings', () => {
  it('設定値を文字列にする。未設定は空欄', () => {
    const draft = draftFromSettings({ total: 15000, categories: [{ category_id: 3, category_name: '交通費', amount: 1000 }] }, categories)
    expect(draft).toEqual({ total: '15000', categories: { 1: '', 3: '1000', 7: '' } })
  })
  it('全体が未設定なら空欄', () => {
    expect(draftFromSettings({ total: null, categories: [] }, categories).total).toBe('')
  })
})

describe('toBudgetInput', () => {
  it('入力は文字列のまま送る(空欄も「予算なし」として送る)。すべてのカテゴリを含める', () => {
    expect(toBudgetInput({ total: '１５，０００', categories: { 1: '', 3: '¥1,000', 7: ' 500 ' } })).toEqual({
      total: '１５，０００', categories: { 1: '', 3: '¥1,000', 7: ' 500 ' },
    })
  })
})

describe('budgetFieldKey', () => {
  it('サーバーの項目名と同じ', () => {
    expect(budgetFieldKey('total')).toBe('total')
    expect(budgetFieldKey(7)).toBe('categories.7')
  })
})

describe('budgetSavedMessage', () => {
  const saved: BudgetOverview = {
    month: '2026-12', total: status(15000),
    categories: [{ category_id: 3, category_name: '交通費', status: status(1000) }],
  }
  it('入力と保存した値が違う項目を知らせる', () => {
    const msg = budgetSavedMessage({ total: '１５，０００', categories: { 1: '', 3: '1000', 7: '' } }, saved, categories)
    expect(msg).toBe('予算を保存しました(全体: 入力「１５，０００」→ ¥15,000 として保存)')
  })
  it('複数の項目', () => {
    const msg = budgetSavedMessage({ total: '15000', categories: { 1: '', 3: '¥1,000', 7: '' } }, { ...saved, total: status(15000) }, categories)
    expect(msg).toBe('予算を保存しました(交通費: 入力「¥1,000」→ ¥1,000 として保存)')
    const both = budgetSavedMessage({ total: '1万', categories: { 3: '１０００' } }, saved, categories)
    expect(both).toBe('予算を保存しました(全体: 入力「1万」→ ¥15,000 として保存、交通費: 入力「１０００」→ ¥1,000 として保存)')
  })
  it('同じなら通知だけ。空欄(削除)は変換として扱わない', () => {
    expect(budgetSavedMessage({ total: '15000', categories: { 1: '', 3: ' 1000 ' } }, saved, categories)).toBe('予算を保存しました')
  })
})
