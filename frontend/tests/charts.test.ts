import { describe, expect, it } from 'vitest'
import {
  CATEGORY_PALETTE, OTHER_COLOR, TREND_COLORS, categoryColors, donutOption, toDonutData, toTrendData,
  trendOption, trendTooltipText,
} from '../src/lib/charts'

const Y = '¥' // 半角の ¥(Streamlit 版と同じ)
const categories = [
  { id: 1, name: '食費' }, { id: 2, name: '日用品' }, { id: 3, name: '交通費' },
]

describe('categoryColors', () => {
  it('カテゴリ id の並び順にパレットを割り当てる(Streamlit 版と同じ)', () => {
    const colors = categoryColors([{ id: 3, name: '交通費' }, ...categories.slice(0, 2)])
    expect(colors.get(1)).toBe(CATEGORY_PALETTE[0])
    expect(colors.get(2)).toBe(CATEGORY_PALETTE[1])
    expect(colors.get(3)).toBe(CATEGORY_PALETTE[2])
  })
  it('パレットより多いときは繰り返す', () => {
    const many = Array.from({ length: 12 }, (_, i) => ({ id: i + 1, name: `c${i}` }))
    expect(categoryColors(many).get(11)).toBe(CATEGORY_PALETTE[0])
  })
})

describe('toDonutData', () => {
  it('金額の大きい順に並べ、色を付ける。0 円は除く', () => {
    const colors = categoryColors(categories)
    const data = toDonutData([
      { category_id: 1, category_name: '食費', total: 500 },
      { category_id: 3, category_name: '交通費', total: 1200 },
      { category_id: 2, category_name: '日用品', total: 0 },
    ], colors)
    expect(data).toEqual([
      { id: 3, name: '交通費', value: 1200, color: CATEGORY_PALETTE[2] },
      { id: 1, name: '食費', value: 500, color: CATEGORY_PALETTE[0] },
    ])
  })
  it('色がないカテゴリは灰色', () => {
    const data = toDonutData([{ category_id: 99, category_name: '?', total: 1 }], new Map())
    expect(data[0]?.color).toBe(OTHER_COLOR)
  })
})

describe('toTrendData', () => {
  it('月のラベル・金額・表示中の月の色', () => {
    const data = toTrendData(
      [{ month: '2026-11', total: 5000 }, { month: '2026-12', total: 14400 }],
      { year: 2026, month: 12 },
    )
    expect(data).toEqual([
      { label: '2026年11月', value: 5000, color: TREND_COLORS.other },
      { label: '2026年12月', value: 14400, color: TREND_COLORS.current },
    ])
  })
  it('月の形式が不正な点は除く', () => {
    expect(toTrendData([{ month: 'x', total: 1 }], { year: 2026, month: 12 })).toEqual([])
  })
})

describe('trendTooltipText', () => {
  it('「2026年12月」と「¥1,234」', () => {
    expect(trendTooltipText('2026年12月', 1234)).toEqual(['2026年12月', `${Y}1,234`])
  })
})

describe('trendOption', () => {
  const bars = [{ label: '2026年12月', value: 1234, color: TREND_COLORS.current }]
  it('全体予算があれば、赤い破線の横線を引く', () => {
    const option = trendOption(bars, 15000) as any
    const line = option.series[0].markLine
    expect(line.data[0].yAxis).toBe(15000)
    expect(line.lineStyle.color).toBe(TREND_COLORS.budget)
    expect(line.lineStyle.type).toEqual([6, 4])
    expect(option.yAxis.axisLabel.formatter(25000)).toBe(`${Y}25,000`)
    expect(option.xAxis.data).toEqual(['2026年12月'])
    expect(option.series[0].data[0]).toEqual({ value: 1234, itemStyle: { color: TREND_COLORS.current } })
  })
  it('全体予算がなければ横線なし', () => {
    const option = trendOption(bars, null) as any
    expect(option.series[0].markLine).toBeUndefined()
  })
  it('ツールチップは HTML 文字列ではなく要素(テキストとして入れる)', () => {
    const option = trendOption(bars, null) as any
    const el = option.tooltip.formatter([{ dataIndex: 0 }]) as HTMLElement
    expect(el.textContent).toContain('2026年12月')
    expect(el.textContent).toContain(`${Y}1,234`)
  })
})

describe('donutOption', () => {
  it('カテゴリ名はテキストとして扱う(ツールチップに HTML を解釈させない)', () => {
    const name = '<b>太字</b><script>alert(1)</script>'
    const option = donutOption([{ id: 1, name, value: 100, color: '#000' }], `${Y}100`) as any
    const el = option.tooltip.formatter({ dataIndex: 0, percent: 100 }) as HTMLElement
    expect(el.textContent).toContain(name)
    expect(el.querySelector('b')).toBeNull()
    expect(el.querySelector('script')).toBeNull()
    expect(option.series[0].data[0]).toMatchObject({ name, value: 100, itemStyle: { color: '#000' } })
    expect(option.title.text).toBe(`${Y}100`)
  })
})
