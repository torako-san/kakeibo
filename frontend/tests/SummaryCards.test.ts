import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import SummaryCards from '../src/components/SummaryCards.vue'
import type { MonthSummary } from '../src/api/types'

const Y = '¥' // 半角の ¥(Streamlit 版と同じ)
const base: MonthSummary = {
  month: '2026-12', total: 14400, count: 7, previous_total: 5000, difference: 9400, change_rate: 1.88,
}

describe('SummaryCards', () => {
  it('支出合計・件数・前月比を表示する', () => {
    const w = mount(SummaryCards, { props: { summary: base } })
    expect(w.get('[data-test="total"]').text()).toBe(`${Y}14,400`)
    expect(w.get('[data-test="count"]').text()).toBe('7件')
    expect(w.get('[data-test="rate"]').text()).toBe('+188.0%')
    const delta = w.get('[data-test="delta"]')
    expect(delta.text()).toBe('+9,400円')
    expect(delta.classes()).toContain('delta-up') // 支出の増加は赤
    expect(w.text()).toContain(`前月 ${Y}5,000`)
  })
  it('減少は delta-down', () => {
    const w = mount(SummaryCards, { props: { summary: { ...base, difference: -100, change_rate: -0.02 } } })
    expect(w.get('[data-test="delta"]').classes()).toContain('delta-down')
    expect(w.get('[data-test="rate"]').text()).toBe('-2.0%')
  })
  it('前月の支出がないときは — と理由', () => {
    const w = mount(SummaryCards, { props: { summary: { ...base, previous_total: 0, difference: 14400, change_rate: null } } })
    expect(w.get('[data-test="rate"]').text()).toBe('—')
    expect(w.find('[data-test="delta"]').exists()).toBe(false)
    expect(w.text()).toContain('前月の支出がないため比較できません')
  })
})
