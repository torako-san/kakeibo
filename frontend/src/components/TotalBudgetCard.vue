<script setup lang="ts">
import type { BudgetStatus } from '../api/types'
import { totalBudgetLabel } from '../lib/budget'
import type { YearMonth } from '../lib/month'
import BudgetRow from './BudgetRow.vue'

defineProps<{ month: YearMonth; status: BudgetStatus }>()
</script>

<template>
  <section class="card total-budget" aria-label="全体予算">
    <BudgetRow :name="totalBudgetLabel(month)" :status="status" />
  </section>
</template>
