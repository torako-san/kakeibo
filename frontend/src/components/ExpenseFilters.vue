<script setup lang="ts">
// 検索バー(メモのキーワード・カテゴリの複数選択・期間)
import type { Category } from '../api/types'
import { OTHER_COLOR } from '../lib/charts'
import type { ExpenseFilters } from '../lib/filters'

defineProps<{ categories: readonly Category[]; colors: ReadonlyMap<number, string> }>()
const model = defineModel<ExpenseFilters>({ required: true })

function update(patch: Partial<ExpenseFilters>) {
  model.value = { ...model.value, ...patch }
}
function toggleCategory(id: number) {
  const ids = model.value.categoryIds
  update({ categoryIds: ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id] })
}
const value = (e: Event) => (e.target as HTMLInputElement).value
</script>

<template>
  <div class="filters">
    <div class="filter-row">
      <label class="filter">
        <span class="filter-label">キーワード</span>
        <input type="search" data-test="keyword" placeholder="メモを検索" :value="model.keyword"
          @input="update({ keyword: value($event) })" />
      </label>
      <label class="filter">
        <span class="filter-label">開始日</span>
        <input type="date" data-test="start" :value="model.start" @change="update({ start: value($event) })" />
      </label>
      <label class="filter">
        <span class="filter-label">終了日</span>
        <input type="date" data-test="end" :value="model.end" @change="update({ end: value($event) })" />
      </label>
    </div>
    <div class="chips" role="group" aria-label="カテゴリ(複数選択できます。未選択はすべて)">
      <button v-for="c in categories" :key="c.id" type="button" class="chip" data-test="category-chip" :data-id="c.id"
        :aria-pressed="model.categoryIds.includes(c.id)"
        :style="{ '--chip-color': colors.get(c.id) ?? OTHER_COLOR }" @click="toggleCategory(c.id)">
        {{ c.name }}
      </button>
      <button v-if="model.categoryIds.length" type="button" class="text-button small" @click="update({ categoryIds: [] })">カテゴリをすべてに戻す</button>
    </div>
  </div>
</template>
