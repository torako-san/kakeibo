// ユーザーが入力した文字列(カテゴリ名など)は、HTML として解釈せず、文字のまま表示する
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import BudgetCard from '../src/components/BudgetCard.vue'
import BudgetRow from '../src/components/BudgetRow.vue'
import type { BudgetStatus } from '../src/api/types'

const NASTY = '<script>alert(1)</script><b>太字</b>&amp;'
const status: BudgetStatus = { spent: 500, budget: 1000, level: 'ok', percent: 50, remaining: 500, over: 0, progress: 0.5 }

describe('文字のまま表示', () => {
  it('予算カードのカテゴリ名', () => {
    const w = mount(BudgetCard, {
      props: { items: [{ category_id: 1, category_name: NASTY, status }] },
    })
    expect(w.text()).toContain(NASTY)
    expect(w.find('script').exists()).toBe(false)
    expect(w.find('b').exists()).toBe(false)
    expect(w.html()).toContain('&lt;script&gt;')
  })
  it('予算の行', () => {
    const w = mount(BudgetRow, { props: { name: NASTY, status } })
    expect(w.get('.budget-name').text()).toBe(NASTY)
    expect(w.find('b').exists()).toBe(false)
  })
})

describe('v-html の禁止', () => {
  it('どの .vue ファイルも v-html・innerHTML を使っていない', () => {
    const files = import.meta.glob('../src/**/*.{vue,ts}', { query: '?raw', import: 'default', eager: true }) as Record<string, string>
    const sources = Object.entries(files).filter(([path]) => !path.endsWith('.d.ts'))
    expect(sources.length).toBeGreaterThan(10)
    const offenders = sources.filter(([, src]) => /v-html|innerHTML|outerHTML|insertAdjacentHTML/.test(src)).map(([p]) => p)
    expect(offenders).toEqual([])
  })
})
