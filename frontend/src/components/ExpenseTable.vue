<script setup lang="ts">
// 明細の表。チェックボックスの状態は、支出の ID(selected)から決める。行の key も ID
import type { Expense } from '../api/types'
import { OTHER_COLOR } from '../lib/charts'
import { formatDate, formatYen } from '../lib/format'
import type { Selection } from '../lib/selection'
import CategoryTag from './CategoryTag.vue'

defineProps<{
  rows: readonly Expense[]
  selected: Selection
  header: 'none' | 'some' | 'all'
  colors: ReadonlyMap<number, string>
}>()
const emit = defineEmits<{ toggle: [id: number, on: boolean]; toggleAll: [on: boolean] }>()
const checked = (e: Event) => (e.target as HTMLInputElement).checked
</script>

<template>
  <div class="table-wrap">
    <table class="expense-table">
      <thead>
        <tr>
          <th class="col-check">
            <input type="checkbox" data-test="select-all-visible" aria-label="表示中の行をすべて選択"
              :checked="header === 'all'" :indeterminate="header === 'some'" @change="emit('toggleAll', checked($event))" />
          </th>
          <th class="col-date">日付</th>
          <th class="col-category">カテゴリ</th>
          <th>メモ</th>
          <th class="num col-amount">金額</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in rows" :key="row.id" data-test="expense-row" :data-id="row.id" :class="{ selected: selected.has(row.id) }">
          <td class="col-check">
            <input type="checkbox" data-test="select-row" :checked="selected.has(row.id)"
              :aria-label="`${formatDate(row.date)} ${row.category_name} ${formatYen(row.amount)} を選択`"
              @change="emit('toggle', row.id, checked($event))" />
          </td>
          <td class="date">{{ formatDate(row.date) }}</td>
          <td><CategoryTag :name="row.category_name" :color="colors.get(row.category_id) ?? OTHER_COLOR" /></td>
          <td class="memo">{{ row.memo }}</td>
          <td class="num amount">{{ formatYen(row.amount) }}</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
