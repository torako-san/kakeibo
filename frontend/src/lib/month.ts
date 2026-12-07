// 年月の計算(純粋な関数)。API とは "YYYY-MM" でやりとりする

export type YearMonth = { readonly year: number; readonly month: number }

const PATTERN = /^(\d{4})-(\d{2})$/

export function parseYearMonth(text: string): YearMonth | null {
  const m = PATTERN.exec(text)
  if (!m) return null
  const year = Number(m[1])
  const month = Number(m[2])
  return month >= 1 && month <= 12 ? { year, month } : null
}

export function toParam(ym: YearMonth): string {
  return `${String(ym.year).padStart(4, '0')}-${String(ym.month).padStart(2, '0')}`
}

export function shiftMonth(ym: YearMonth, delta: number): YearMonth {
  const index = ym.year * 12 + (ym.month - 1) + delta
  return { year: Math.floor(index / 12), month: (index % 12 + 12) % 12 + 1 }
}

/** 「2026年12月」 */
export function monthLabel(ym: YearMonth): string {
  return `${ym.year}年${ym.month}月`
}

/** 「12月」 */
export function monthNumberLabel(ym: YearMonth): string {
  return `${ym.month}月`
}

export function currentYearMonth(now: Date = new Date()): YearMonth {
  return { year: now.getFullYear(), month: now.getMonth() + 1 }
}

export function isSameMonth(a: YearMonth, b: YearMonth): boolean {
  return a.year === b.year && a.month === b.month
}

/** 日付を YYYY-MM-DD にする(ローカル時刻)。 */
export function toIsoDate(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
