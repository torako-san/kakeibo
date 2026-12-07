<script setup lang="ts">
// 明細のカード(検索バー・表・選択の操作・ページ分け)
import type { ApiError } from '../api/errors'
import type { Category, Expense } from '../api/types'
import type { AsyncStatus } from '../composables/useAsyncData'
import type { ExpenseFilters as Filters } from '../lib/filters'
import { pageRangeLabel } from '../lib/filters'
import { formatYen } from '../lib/format'
import type { Selection } from '../lib/selection'
import ExpenseFilters from './ExpenseFilters.vue'
import ExpenseTable from './ExpenseTable.vue'
import StatusMessage from './StatusMessage.vue'

defineProps<{
  categories: readonly Category[]
  colors: ReadonlyMap<number, string>
  rows: readonly Expense[]
  status: AsyncStatus
  error: ApiError | null
  selected: Selection
  header: 'none' | 'some' | 'all'
  selectedCount: number
  canEdit: boolean
  totalCount: number
  totalAmount: number
  page: number
  pages: number
  pageSize: number
}>()
const filters = defineModel<Filters>('filters', { required: true })
const emit = defineEmits<{
  toggle: [id: number, on: boolean]
  toggleAll: [on: boolean]
  selectAll: []
  clear: []
  edit: []
  delete: []
  page: [number]
  retry: []
}>()
</script>

<template>
  <section class="card expenses" aria-labelledby="expenses-title">
    <h3 id="expenses-title" class="card-title">明細</h3>
    <ExpenseFilters v-model="filters" :categories="categories" :colors="colors" />

    <StatusMessage v-if="status === 'loading' && rows.length === 0" kind="loading" />
    <StatusMessage v-else-if="status === 'error'" kind="error" :error="error" @retry="emit('retry')" />
    <p v-else-if="rows.length === 0" class="status status-empty caption" data-test="expenses-empty">条件に合う支出はありません。</p>
    <ExpenseTable v-else :class="{ stale: status === 'loading' }" :rows="rows" :selected="selected" :header="header"
      :colors="colors" @toggle="(id, on) => emit('toggle', id, on)" @toggle-all="(on) => emit('toggleAll', on)" />

    <div class="table-footer">
      <p class="caption" data-test="total-count">
        {{ totalCount }}件 / 合計 {{ formatYen(totalAmount) }}
        <span v-if="selectedCount > 0"> — {{ selectedCount }}件を選択中</span>
        <span v-else-if="totalCount > 0"> — 行を選択して編集・削除できます</span>
      </p>
      <div class="actions">
        <button type="button" class="button" data-test="select-all" :disabled="rows.length === 0 || status === 'loading'" @click="emit('selectAll')">すべて選択</button>
        <button type="button" class="button" data-test="clear-selection" :disabled="selectedCount === 0" @click="emit('clear')">選択解除</button>
        <button type="button" class="button" data-test="edit" :disabled="!canEdit || status === 'loading'" @click="emit('edit')">編集</button>
        <button type="button" class="button button-danger-outline" data-test="delete" :disabled="selectedCount === 0 || status === 'loading'" @click="emit('delete')">削除…</button>
      </div>
    </div>

    <nav v-if="pages > 1" class="pager" aria-label="ページ">
      <button type="button" class="button" data-test="prev-page" :disabled="page === 0" @click="emit('page', page - 1)">‹ 前へ</button>
      <span class="caption">{{ page + 1 }} / {{ pages }} ページ({{ pageRangeLabel(page, pageSize, totalCount, rows.length) }})</span>
      <button type="button" class="button" data-test="next-page" :disabled="page >= pages - 1" @click="emit('page', page + 1)">次へ ›</button>
    </nav>
  </section>
</template>
