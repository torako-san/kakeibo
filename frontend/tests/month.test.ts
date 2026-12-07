import { describe, expect, it } from 'vitest'
import {
  currentYearMonth, isSameMonth, monthLabel, monthNumberLabel, parseYearMonth, shiftMonth, toParam,
} from '../src/lib/month'

describe('parseYearMonth / toParam', () => {
  it('YYYY-MM を読み書きする', () => {
    expect(parseYearMonth('2026-12')).toEqual({ year: 2026, month: 12 })
    expect(toParam({ year: 2026, month: 3 })).toBe('2026-03')
    expect(toParam({ year: 987, month: 1 })).toBe('0987-01')
  })
  it('形式が正しくなければ null', () => {
    for (const s of ['2026-13', '2026-00', '2026-1', '202612', '', 'abcd-ef', '2026-12-01']) {
      expect(parseYearMonth(s)).toBeNull()
    }
  })
})

describe('shiftMonth', () => {
  it('年をまたいで前後に動かす', () => {
    expect(shiftMonth({ year: 2026, month: 12 }, 1)).toEqual({ year: 2027, month: 1 })
    expect(shiftMonth({ year: 2026, month: 1 }, -1)).toEqual({ year: 2025, month: 12 })
    expect(shiftMonth({ year: 2026, month: 6 }, -18)).toEqual({ year: 2024, month: 12 })
    expect(shiftMonth({ year: 2026, month: 6 }, 0)).toEqual({ year: 2026, month: 6 })
  })
})

describe('表示・比較', () => {
  it('monthLabel は「2026年12月」(ゼロ埋めなし)', () => {
    expect(monthLabel({ year: 2026, month: 12 })).toBe('2026年12月')
    expect(monthLabel({ year: 2026, month: 3 })).toBe('2026年3月')
  })
  it('monthNumberLabel は「3月」', () => {
    expect(monthNumberLabel({ year: 2026, month: 3 })).toBe('3月')
  })
  it('currentYearMonth は渡した日付の月', () => {
    expect(currentYearMonth(new Date(2026, 11, 6))).toEqual({ year: 2026, month: 12 })
    expect(currentYearMonth(new Date(2027, 0, 31, 23, 59))).toEqual({ year: 2027, month: 1 })
  })
  it('isSameMonth', () => {
    expect(isSameMonth({ year: 2026, month: 12 }, { year: 2026, month: 12 })).toBe(true)
    expect(isSameMonth({ year: 2026, month: 12 }, { year: 2025, month: 12 })).toBe(false)
  })
})
