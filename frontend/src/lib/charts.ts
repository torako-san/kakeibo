// グラフ用のデータ変換と ECharts の設定(純粋な関数)。
// ツールチップは HTML 文字列を返さず、textContent で作った要素を返す(カテゴリ名を HTML として解釈させない)
import type { Category, CategoryTotal, TrendPoint } from '../api/types'
import { formatYen } from './format'
import { type YearMonth, isSameMonth, monthLabel, parseYearMonth } from './month'

// カテゴリの色。カテゴリ id 順に割り当てる(Streamlit 版の CATEGORY_PALETTE と同じ)
export const CATEGORY_PALETTE = [
  '#F08A5D', '#5DB7A5', '#5B8DEF', '#8E7CC3', '#F2C14E',
  '#4FB3D9', '#E8708F', '#9CC25B', '#D9675F', '#A0A6B1',
] as const
export const OTHER_COLOR = '#A0A6B1'
export const TREND_COLORS = { current: '#4F46E5', other: '#A5B4FC', budget: '#E5484D' } as const
const TEXT_COLOR = '#1F2937'
const MUTED_COLOR = '#6B7280'
const GRID_COLOR = '#E3E6EE'
const FONT = "'Hiragino Sans', 'Hiragino Kaku Gothic ProN', 'Noto Sans JP', 'Yu Gothic UI', Meiryo, sans-serif"

export function categoryColors(categories: readonly Category[]): Map<number, string> {
  const sorted = [...categories].sort((a, b) => a.id - b.id)
  return new Map(sorted.map((c, i) => [c.id, CATEGORY_PALETTE[i % CATEGORY_PALETTE.length]!]))
}

export type DonutItem = { id: number; name: string; value: number; color: string }

export function toDonutData(totals: readonly CategoryTotal[], colors: ReadonlyMap<number, string>): DonutItem[] {
  return totals
    .filter((t) => t.total > 0)
    .map((t) => ({ id: t.category_id, name: t.category_name, value: t.total, color: colors.get(t.category_id) ?? OTHER_COLOR }))
    .sort((a, b) => b.value - a.value)
}

export type TrendBar = { label: string; value: number; color: string }

export function toTrendData(points: readonly TrendPoint[], current: YearMonth): TrendBar[] {
  const bars: TrendBar[] = []
  for (const p of points) {
    const ym = parseYearMonth(p.month)
    if (!ym) continue
    bars.push({ label: monthLabel(ym), value: p.total, color: isSameMonth(ym, current) ? TREND_COLORS.current : TREND_COLORS.other })
  }
  return bars
}

/** ツールチップの2行(「2026年12月」と「￥1,234」)。 */
export function trendTooltipText(label: string, value: number): [string, string] {
  return [label, formatYen(value)]
}

/** 行の配列から、テキストだけのツールチップ要素を作る。 */
function tooltipElement(lines: readonly string[], color?: string): HTMLElement {
  const root = document.createElement('div')
  lines.forEach((text, i) => {
    const line = document.createElement('div')
    if (i === 0 && color) {
      const dot = document.createElement('span')
      dot.style.cssText = `display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px;background:${color}`
      line.append(dot)
    }
    line.append(document.createTextNode(text))
    if (i > 0) line.style.fontWeight = '700'
    root.append(line)
  })
  return root
}

type IndexParam = { dataIndex: number; percent?: number }
const firstParam = (p: IndexParam | IndexParam[]): IndexParam | undefined => (Array.isArray(p) ? p[0] : p)

// ECharts の型(EChartsOption)に依存させず、テストしやすいように plain object を返す
export type ChartOption = Record<string, unknown>

export function donutOption(items: readonly DonutItem[], centerText: string): ChartOption {
  return {
    textStyle: { fontFamily: FONT },
    title: {
      text: centerText,
      left: '50%',
      top: '40%',
      textAlign: 'center',
      textVerticalAlign: 'middle',
      textStyle: { fontSize: 22, fontWeight: 'bold', color: TEXT_COLOR, fontFamily: FONT },
    },
    tooltip: {
      trigger: 'item',
      formatter: (p: IndexParam | IndexParam[]) => {
        const param = firstParam(p)
        const item = param ? items[param.dataIndex] : undefined
        if (!item) return ''
        return tooltipElement([item.name, `${formatYen(item.value)}(${(param?.percent ?? 0).toFixed(1)}%)`], item.color)
      },
    },
    legend: { bottom: 0, left: 'center', icon: 'circle', itemWidth: 10, itemHeight: 10, textStyle: { color: TEXT_COLOR } },
    series: [{
      type: 'pie',
      radius: ['52%', '78%'],
      center: ['50%', '40%'],
      avoidLabelOverlap: true,
      padAngle: 1,
      itemStyle: { borderRadius: 4 },
      label: { show: false },
      labelLine: { show: false },
      data: items.map((item) => ({ name: item.name, value: item.value, itemStyle: { color: item.color } })),
    }],
  }
}

export function trendOption(bars: readonly TrendBar[], budgetLine: number | null): ChartOption {
  const series: Record<string, unknown> = {
    type: 'bar',
    barMaxWidth: 36,
    itemStyle: { borderRadius: [4, 4, 0, 0] },
    data: bars.map((b) => ({ value: b.value, itemStyle: { color: b.color } })),
  }
  if (budgetLine !== null) {
    series.markLine = {
      symbol: 'none',
      silent: true,
      label: { show: false },
      lineStyle: { color: TREND_COLORS.budget, type: [6, 4], width: 2 },
      data: [{ yAxis: budgetLine }],
    }
  }
  return {
    textStyle: { fontFamily: FONT },
    grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
    tooltip: {
      trigger: 'axis',
      axisPointer: { type: 'shadow' },
      formatter: (p: IndexParam | IndexParam[]) => {
        const param = firstParam(p)
        const bar = param ? bars[param.dataIndex] : undefined
        return bar ? tooltipElement(trendTooltipText(bar.label, bar.value)) : ''
      },
    },
    xAxis: {
      type: 'category',
      data: bars.map((b) => b.label),
      axisLabel: { rotate: 40, color: MUTED_COLOR, hideOverlap: true },
      axisLine: { lineStyle: { color: GRID_COLOR } },
      axisTick: { show: false },
    },
    yAxis: {
      type: 'value',
      minInterval: 1,
      // 全体予算の線が棒より上にあっても見えるように、上限に含める
      max: budgetLine === null ? undefined : (v: { max: number }) => Math.max(v.max, budgetLine),
      axisLabel: { color: MUTED_COLOR, formatter: (v: number) => formatYen(v) },
      splitLine: { lineStyle: { color: GRID_COLOR } },
    },
    series: [series],
  }
}
