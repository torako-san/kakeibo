<script setup lang="ts">
import { computed } from 'vue'
import type { ApiError } from '../api/errors'
import type { Trend, TrendRange } from '../api/types'
import type { AsyncStatus } from '../composables/useAsyncData'
import { TREND_RANGES } from '../composables/useTrend'
import { toTrendData, trendOption } from '../lib/charts'
import { formatYen } from '../lib/format'
import type { YearMonth } from '../lib/month'
import EChart from './EChart.vue'
import StatusMessage from './StatusMessage.vue'

const props = defineProps<{
  range: TrendRange
  month: YearMonth
  status: AsyncStatus
  trend: Trend | null
  error: ApiError | null
}>()
const emit = defineEmits<{ 'update:range': [TrendRange]; retry: [] }>()

const bars = computed(() => (props.trend ? toTrendData(props.trend.points, props.month) : []))
const option = computed(() => trendOption(bars.value, props.trend?.budget_line ?? null))
const note = computed(() => {
  const notes = ['すべてのカテゴリ']
  if (props.trend?.budget_line != null) notes.push(`赤い破線: 全体予算 ${formatYen(props.trend.budget_line)}`)
  return notes.join(' / ')
})
</script>

<template>
  <section class="card" aria-labelledby="trend-title">
    <div class="card-head">
      <h3 id="trend-title" class="card-title">月別推移</h3>
      <div class="segmented" role="group" aria-label="期間">
        <button v-for="r in TREND_RANGES" :key="r.value" type="button" :aria-pressed="range === r.value"
          :class="{ active: range === r.value }" @click="emit('update:range', r.value)">{{ r.label }}</button>
      </div>
    </div>
    <StatusMessage v-if="status === 'loading' && !trend" kind="loading" />
    <StatusMessage v-else-if="status === 'error'" kind="error" :error="error" @retry="emit('retry')" />
    <StatusMessage v-else-if="bars.length === 0" kind="empty" message="まだ支出がありません。" />
    <template v-else>
      <EChart :option="option" :height="320" label="月別の支出の棒グラフ" :class="{ stale: status === 'loading' }" />
      <p class="caption">{{ note }}</p>
    </template>
  </section>
</template>
