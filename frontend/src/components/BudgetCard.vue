<script setup lang="ts">
import type { CategoryBudgetStatus } from '../api/types'
import BudgetRow from './BudgetRow.vue'

defineProps<{ items: CategoryBudgetStatus[] }>()
</script>

<template>
  <section class="card" aria-labelledby="budget-title">
    <h3 id="budget-title" class="card-title">予算</h3>
    <p v-if="items.length === 0" class="caption">カテゴリ別の予算は未設定です。</p>
    <BudgetRow v-for="item in items" :key="item.category_id" :name="item.category_name" :status="item.status" />
  </section>
</template>
