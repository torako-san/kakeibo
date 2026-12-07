// 金額・件数などの表示用の文字列を作る(純粋な関数)

const yenFormat = new Intl.NumberFormat('ja-JP', { style: 'currency', currency: 'JPY' })
const signedFormat = new Intl.NumberFormat('ja-JP', { signDisplay: 'always' })
const numberFormat = new Intl.NumberFormat('ja-JP')

export const NO_VALUE = '—'

/** 円の金額(例: ￥1,234)。 */
export function formatYen(amount: number): string {
  return yenFormat.format(amount)
}

/** 前月比の増減率(0.1 → +10.0%)。前月が 0(null)なら —。 */
export function formatChangeRate(rate: number | null): string {
  if (rate === null) return NO_VALUE
  const text = (rate * 100).toFixed(1)
  return `${text.startsWith('-') ? text : `+${text}`}%`
}

/** 前月との差額(例: +9,400円)。 */
export function formatDifference(amount: number): string {
  return `${signedFormat.format(amount)}円`
}

export function formatCount(count: number): string {
  return `${numberFormat.format(count)}件`
}

export function formatPercent(percent: number | null): string {
  return percent === null ? NO_VALUE : `${percent}%`
}
