import { describe, expect, it } from 'vitest'
import { formatChangeRate, formatCount, formatDifference, formatPercent, formatYen } from '../src/lib/format'

// Intl.NumberFormat('ja-JP', JPY) の通貨記号は全角の「￥」(U+FFE5)
const Y = '￥'

describe('formatYen', () => {
  it('整数の円を3桁区切りで表示する', () => {
    expect(formatYen(1234)).toBe(`${Y}1,234`)
    expect(formatYen(0)).toBe(`${Y}0`)
    expect(formatYen(12345678)).toBe(`${Y}12,345,678`)
  })
  it('負の値', () => {
    expect(formatYen(-500)).toBe(`-${Y}500`)
  })
})

describe('formatChangeRate', () => {
  it('符号付き・小数1桁のパーセント(Streamlit 版の {rate:+.1%} と同じ)', () => {
    expect(formatChangeRate(1.88)).toBe('+188.0%')
    expect(formatChangeRate(-0.25)).toBe('-25.0%')
    expect(formatChangeRate(0)).toBe('+0.0%')
    expect(formatChangeRate(0.12345)).toBe('+12.3%')
  })
  it('前月がない(null)ときは —', () => {
    expect(formatChangeRate(null)).toBe('—')
  })
})

describe('formatDifference', () => {
  it('符号付き・3桁区切り・「円」(Streamlit 版の {:+,}円 と同じ)', () => {
    expect(formatDifference(9400)).toBe('+9,400円')
    expect(formatDifference(-1200)).toBe('-1,200円')
    expect(formatDifference(0)).toBe('+0円')
  })
})

describe('件数・パーセント', () => {
  it('formatCount', () => {
    expect(formatCount(0)).toBe('0件')
    expect(formatCount(1234)).toBe('1,234件')
  })
  it('formatPercent', () => {
    expect(formatPercent(96)).toBe('96%')
    expect(formatPercent(null)).toBe('—')
  })
})
