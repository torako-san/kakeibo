// 明細の一覧(絞り込み・ページ分け)。
// 絞り込みの変更は、入力が落ち着いてから(デバウンス)API を呼ぶ。
// 古い応答で新しい結果を上書きしないのは useAsyncData が担う(前のリクエストを中断し、最後の結果だけを使う)
import { type Ref, computed, onScopeDispose, ref, shallowRef, watch } from 'vue'
import { api } from '../api/client'
import type { Expense } from '../api/types'
import {
  type ExpenseFilters, PAGE_SIZE, defaultFilters, pageCount, sameFilters, toExpenseQuery, withMonth,
} from '../lib/filters'
import type { YearMonth } from '../lib/month'
import { useAsyncData } from './useAsyncData'

export const FILTER_DEBOUNCE_MS = 300

function clone(f: ExpenseFilters): ExpenseFilters {
  return { ...f, categoryIds: [...f.categoryIds] }
}

export function useExpenseList(month: Ref<YearMonth>, pageSize = PAGE_SIZE) {
  /** 入力中の条件(検索バーと双方向)。 */
  const filters = ref<ExpenseFilters>(defaultFilters(month.value))
  /** API に送った条件。 */
  const applied = shallowRef<ExpenseFilters>(clone(filters.value))
  const page = ref(0)
  let timer: ReturnType<typeof setTimeout> | undefined

  function apply() {
    clearTimeout(timer)
    const next = clone(filters.value)
    if (sameFilters(next, applied.value)) return
    applied.value = next
    page.value = 0
  }

  watch(filters, () => {
    clearTimeout(timer)
    timer = setTimeout(apply, FILTER_DEBOUNCE_MS)
  }, { deep: true })

  // 月ナビで月を変えたら、期間をその月にして、すぐに読み直す
  watch(month, (ym) => {
    filters.value = withMonth(filters.value, ym)
    apply()
  })
  onScopeDispose(() => clearTimeout(timer))

  const query = computed(() => toExpenseQuery(applied.value, page.value, pageSize))
  const list = useAsyncData(query, (q, signal) => api.expenses(q, signal))

  /** 表示中の行。読み込みに失敗したら空(選択の対象にしない)。 */
  const rows = computed<Expense[]>(() => (list.status.value === 'error' ? [] : list.data.value?.items ?? []))
  const totalCount = computed(() => list.data.value?.total_count ?? 0)
  const totalAmount = computed(() => list.data.value?.total_amount ?? 0)
  const pages = computed(() => pageCount(totalCount.value, pageSize))

  // 削除で最後のページが空になったら、存在する最後のページへ戻る
  watch(list.data, (data) => {
    if (data && data.items.length === 0 && data.total_count > 0 && page.value > 0) {
      page.value = pageCount(data.total_count, pageSize) - 1
    }
  })

  function setPage(p: number) {
    page.value = Math.min(Math.max(0, p), pages.value - 1)
  }

  return { filters, appliedFilters: applied, page, pageSize, rows, totalCount, totalAmount, pages, list, setPage, reload: list.reload }
}
