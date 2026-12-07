import { describe, expect, it } from 'vitest'
import {
  defaultFilters, monthRange, pageCount, pageRangeLabel, sameFilters, toExpenseQuery, withMonth,
} from '../src/lib/filters'

describe('期間', () => {
  it('月の初日と末日', () => {
    expect(monthRange({ year: 2026, month: 12 })).toEqual({ start: '2026-12-01', end: '2026-12-31' })
    expect(monthRange({ year: 2028, month: 2 })).toEqual({ start: '2028-02-01', end: '2028-02-29' })
    expect(monthRange({ year: 2026, month: 2 })).toEqual({ start: '2026-02-01', end: '2026-02-28' })
  })
  it('既定の絞り込みは、月ナビの月', () => {
    expect(defaultFilters({ year: 2026, month: 11 })).toEqual({ keyword: '', categoryIds: [], start: '2026-11-01', end: '2026-11-30' })
  })
  it('withMonth は期間だけを置き換える', () => {
    const f = { keyword: 'ランチ', categoryIds: [1], start: '2026-01-05', end: '' }
    expect(withMonth(f, { year: 2026, month: 12 })).toEqual({ keyword: 'ランチ', categoryIds: [1], start: '2026-12-01', end: '2026-12-31' })
  })
})

describe('toExpenseQuery', () => {
  it('API の limit と offset にする', () => {
    expect(toExpenseQuery(defaultFilters({ year: 2026, month: 12 }), 2, 20)).toEqual({
      start: '2026-12-01', end: '2026-12-31', limit: 20, offset: 40,
    })
  })
  it('キーワードは前後の空白を除き、空なら送らない。カテゴリは重複を除いて昇順', () => {
    const q = toExpenseQuery({ keyword: '  映画 ', categoryIds: [7, 1, 7], start: '', end: '' }, 0, 20)
    expect(q).toEqual({ keyword: '映画', category_ids: [1, 7], limit: 20, offset: 0 })
    expect(toExpenseQuery({ keyword: '   ', categoryIds: [], start: '', end: '' }, 0, 20)).toEqual({ limit: 20, offset: 0 })
  })
})

describe('ページ', () => {
  it('pageCount は最低 1', () => {
    expect(pageCount(0, 20)).toBe(1)
    expect(pageCount(20, 20)).toBe(1)
    expect(pageCount(21, 20)).toBe(2)
  })
  it('pageRangeLabel', () => {
    expect(pageRangeLabel(0, 20, 45, 20)).toBe('1〜20件目')
    expect(pageRangeLabel(2, 20, 45, 5)).toBe('41〜45件目')
    expect(pageRangeLabel(0, 20, 0, 0)).toBe('')
  })
  it('sameFilters', () => {
    const a = { keyword: 'a', categoryIds: [1, 3], start: '', end: '' }
    expect(sameFilters(a, { ...a, categoryIds: [3, 1] })).toBe(true)
    expect(sameFilters(a, { ...a, keyword: 'b' })).toBe(false)
  })
})
