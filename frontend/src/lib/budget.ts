// 予算の進捗の表示(純粋な関数)。
// 注意(80% 以上)・超過(100% 超)の判定はサーバー(kakeibo.budget)が level で返す。
// Streamlit 版と同じ判定にするため、画面では level から色を決めるだけにする
import type { BudgetLevel, BudgetStatus } from '../api/types'
import { formatYen } from './format'
import { type YearMonth, monthNumberLabel } from './month'

export type BudgetTone = BudgetLevel

/** 状態の色(CSS の .tone-ok / .tone-warning / .tone-over / .tone-none)。 */
export function budgetTone(status: BudgetStatus): BudgetTone {
  return status.level
}

/** 「残り ￥600」または「￥2,500 超過」。予算なしは空。 */
export function budgetLeftText(status: BudgetStatus): string {
  if (status.level === 'none' || status.budget === null) return ''
  if (status.level === 'over') return `${formatYen(status.over)} 超過`
  return `残り ${formatYen(status.remaining ?? 0)}`
}

/** 進捗バーの幅(0.96 → "96.0%")。 */
export function progressWidth(progress: number | null): string {
  const value = Math.min(1, Math.max(0, progress ?? 0))
  return `${(value * 100).toFixed(1)}%`
}

export function totalBudgetLabel(month: YearMonth): string {
  return `全体予算(${monthNumberLabel(month)})`
}
