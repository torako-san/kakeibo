<script setup lang="ts">
import type { CategoryBudgetStatus } from '../api/types'
import BudgetRow from './BudgetRow.vue'
import StatusMessage from './StatusMessage.vue'

defineProps<{ items: CategoryBudgetStatus[] }>()
const emit = defineEmits<{ edit: [] }>()
</script>

<template>
  <section class="card" aria-labelledby="budget-title">
    <div class="card-head">
      <h3 id="budget-title" class="card-title">予算</h3>
      <button type="button" class="button small" data-test="open-budget" @click="emit('edit')">予算を設定</button>
    </div>
    <StatusMessage v-if="items.length === 0" kind="empty" message="カテゴリ別の予算は未設定です。「予算を設定」から設定できます。" />
    <BudgetRow v-for="item in items" :key="item.category_id" :name="item.category_name" :status="item.status" />
  </section>
</template>
