// 予算ダイアログの入力(純粋な関数)。金額は入力された文字列のまま送る(正規化はサーバー側)
import type { BudgetInput, BudgetOverview, BudgetSettings, Category } from '../api/types'
import { formatYen } from './format'

export type BudgetDraft = {
  total: string
  categories: Record<number, string>
}

export function draftFromSettings(settings: BudgetSettings, categories: readonly Category[]): BudgetDraft {
  const amounts = new Map(settings.categories.map((c) => [c.category_id, c.amount]))
  return {
    total: settings.total === null ? '' : String(settings.total),
    categories: Object.fromEntries(categories.map((c) => [c.id, amounts.has(c.id) ? String(amounts.get(c.id)) : ''])),
  }
}

/** 入力をそのまま送る。空欄は「予算なし(削除)」としてサーバーが扱う。 */
export function toBudgetInput(draft: BudgetDraft): BudgetInput {
  return { total: draft.total, categories: { ...draft.categories } }
}

/** サーバーのエラーの項目名("total" / "categories.7")。 */
export function budgetFieldKey(field: 'total' | number): string {
  return field === 'total' ? 'total' : `categories.${field}`
}

function note(label: string, raw: string | undefined, saved: number | null | undefined): string | null {
  const entered = (raw ?? '').trim()
  if (entered === '' || saved == null || entered === String(saved)) return null
  return `${label}: 入力「${entered}」→ ${formatYen(saved)} として保存`
}

/** 「予算を保存しました」。入力と保存した値が違う項目は、括弧内で知らせる。 */
export function budgetSavedMessage(draft: BudgetDraft, saved: BudgetOverview, categories: readonly Category[]): string {
  const savedByCategory = new Map(saved.categories.map((c) => [c.category_id, c.status.budget]))
  const notes = [
    note('全体', draft.total, saved.total?.budget),
    ...categories.map((c) => note(c.name, draft.categories[c.id], savedByCategory.get(c.id))),
  ].filter((n): n is string => n !== null)
  return `予算を保存しました${notes.length ? `(${notes.join('、')})` : ''}`
}
