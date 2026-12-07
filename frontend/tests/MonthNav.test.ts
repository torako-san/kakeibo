import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import MonthNav from '../src/components/MonthNav.vue'

const DEC = { year: 2026, month: 12 }

describe('MonthNav', () => {
  it('「2026年12月」を表示し、◀ ▶ で前後の月を通知する', async () => {
    const w = mount(MonthNav, { props: { month: DEC, today: DEC } })
    expect(w.get('[data-test="month-label"]').text()).toBe('2026年12月')
    await w.get('button[aria-label="前月"]').trigger('click')
    await w.get('button[aria-label="次月"]').trigger('click')
    expect(w.emitted('update:month')).toEqual([[{ year: 2026, month: 11 }], [{ year: 2027, month: 1 }]])
  })
  it('今月を表示中は「今月」ボタンを押せない', () => {
    const w = mount(MonthNav, { props: { month: DEC, today: DEC } })
    expect(w.get('[data-test="this-month"]').attributes('disabled')).toBeDefined()
  })
  it('他の月なら「今月」で今月に戻る', async () => {
    const w = mount(MonthNav, { props: { month: { year: 2026, month: 1 }, today: DEC } })
    const btn = w.get('[data-test="this-month"]')
    expect(btn.attributes('disabled')).toBeUndefined()
    await btn.trigger('click')
    expect(w.emitted('update:month')).toEqual([[DEC]])
  })
})
