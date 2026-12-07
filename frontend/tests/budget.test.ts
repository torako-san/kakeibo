import { describe, expect, it } from 'vitest'
import { budgetLeftText, budgetTone, progressWidth, totalBudgetLabel } from '../src/lib/budget'
import type { BudgetStatus } from '../src/api/types'

const Y = '¥' // 半角の ¥(Streamlit 版と同じ)

function status(over: Partial<BudgetStatus>): BudgetStatus {
  return { spent: 0, budget: 1000, level: 'ok', percent: 0, remaining: 1000, over: 0, progress: 0, ...over }
}

describe('budgetTone(状態の色の判定)', () => {
  it('80% 未満は通常、80% 以上は注意、100% 超は超過(判定はサーバーの level)', () => {
    expect(budgetTone(status({ level: 'ok' }))).toBe('ok')
    expect(budgetTone(status({ level: 'warning' }))).toBe('warning')
    expect(budgetTone(status({ level: 'over' }))).toBe('over')
    expect(budgetTone(status({ level: 'none', budget: null }))).toBe('none')
  })
})

describe('budgetLeftText', () => {
  it('残り金額', () => {
    expect(budgetLeftText(status({ remaining: 600 }))).toBe(`残り ${Y}600`)
  })
  it('超過のときは超過額', () => {
    expect(budgetLeftText(status({ level: 'over', remaining: 0, over: 2500 }))).toBe(`${Y}2,500 超過`)
  })
  it('予算なしは空', () => {
    expect(budgetLeftText(status({ level: 'none', budget: null, remaining: null }))).toBe('')
  })
})

describe('progressWidth', () => {
  it('0〜1 を小数1桁の % にする(範囲外は丸める)', () => {
    expect(progressWidth(0.96)).toBe('96.0%')
    expect(progressWidth(0)).toBe('0.0%')
    expect(progressWidth(1)).toBe('100.0%')
    expect(progressWidth(1.5)).toBe('100.0%')
    expect(progressWidth(-1)).toBe('0.0%')
    expect(progressWidth(null)).toBe('0.0%')
  })
})

describe('totalBudgetLabel', () => {
  it('全体予算(12月)', () => {
    expect(totalBudgetLabel({ year: 2026, month: 12 })).toBe('全体予算(12月)')
  })
})
