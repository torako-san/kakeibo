<script setup lang="ts">
import { ref } from 'vue'
import type { TrendRange } from './api/types'
import { useMonthData } from './composables/useMonthData'
import { useTrend } from './composables/useTrend'
import { type YearMonth, currentYearMonth } from './lib/month'
import BudgetCard from './components/BudgetCard.vue'
import CategoryDonut from './components/CategoryDonut.vue'
import MonthNav from './components/MonthNav.vue'
import StatusMessage from './components/StatusMessage.vue'
import SummaryCards from './components/SummaryCards.vue'
import TotalBudgetCard from './components/TotalBudgetCard.vue'
import TrendChart from './components/TrendChart.vue'

const today = currentYearMonth()
const month = ref<YearMonth>(today)
const trendRange = ref<TrendRange>('6')

const monthData = useMonthData(month)
const trend = useTrend(trendRange)
const { status, data, error } = monthData
const { status: trendStatus, data: trendData, error: trendError } = trend
</script>

<template>
  <div class="page">
    <header class="page-header">
      <h1 class="page-title">💴 kakeibo</h1>
      <span class="badge">読み取り専用(Vue 版)</span>
    </header>

    <MonthNav v-model:month="month" :today="today" />

    <StatusMessage v-if="status === 'loading' && !data" kind="loading" class="card" />
    <StatusMessage v-else-if="status === 'error'" kind="error" :error="error" class="card" @retry="monthData.reload()" />
    <div v-else-if="data" class="month-content" :class="{ stale: status === 'loading' }">
      <SummaryCards :summary="data.summary" />
      <TotalBudgetCard v-if="data.budget.total" :month="month" :status="data.budget.total" />
      <div class="columns">
        <div class="column">
          <CategoryDonut :totals="data.categoryTotals" :categories="data.categories" :total="data.summary.total" />
          <BudgetCard :items="data.budget.categories" />
        </div>
        <div class="column">
          <TrendChart v-model:range="trendRange" :month="month" :status="trendStatus" :trend="trendData"
            :error="trendError" @retry="trend.reload()" />
        </div>
      </div>
    </div>
  </div>
</template>
