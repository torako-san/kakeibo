// 通知の文言(純粋な関数)。Streamlit 版(app.py)と同じ文言にする
import type { Expense } from '../api/types'
import { formatMonthDay, formatYen } from './format'

export const GONE_MESSAGE = 'この明細は既に削除されています。編集内容は保存されませんでした。'

/** 入力と保存した金額が見た目上ちがうとき、「(入力「１２３４円」→ ¥1,234 として保存)」。 */
export function conversionNote(raw: string, amount: number): string {
  const entered = raw.trim()
  return entered === String(amount) ? '' : `(入力「${entered}」→ ${formatYen(amount)} として保存)`
}

export function savedMessage(mode: 'create' | 'update', saved: Expense, rawAmount: string): string {
  const verb = mode === 'create' ? 'を登録しました' : 'に更新しました'
  return `${formatMonthDay(saved.date)} ${saved.category_name} ${formatYen(saved.amount)} ${verb}${conversionNote(rawAmount, saved.amount)}`
}

export function deletedMessage(requested: number, deleted: number): string {
  const missing = requested - deleted
  return `${deleted}件を削除しました${missing > 0 ? `(${missing}件は既に削除されていました)` : ''}`
}
