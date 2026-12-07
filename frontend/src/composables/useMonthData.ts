// 月ごとの表示に必要なデータ(サマリー・カテゴリ別・予算・カテゴリ一覧)をまとめて読む
import type { Ref } from 'vue'
import { api } from '../api/client'
import type { BudgetOverview, Category, CategoryTotal, MonthSummary } from '../api/types'
import type { YearMonth } from '../lib/month'
import { useAsyncData } from './useAsyncData'

export type MonthData = {
  summary: MonthSummary
  categories: Category[]
  categoryTotals: CategoryTotal[]
  budget: BudgetOverview
}

export function useMonthData(month: Ref<YearMonth>) {
  return useAsyncData(month, async (ym, signal): Promise<MonthData> => {
    const [summary, categories, categoryTotals, budget] = await Promise.all([
      api.monthSummary(ym, signal),
      api.categories(signal),
      api.categoryTotals(ym, signal),
      api.budgetOverview(ym, signal),
    ])
    return { summary, categories, categoryTotals, budget }
  })
}
