<script setup lang="ts">
import { computed } from 'vue'
import type { MonthSummary } from '../api/types'
import { formatChangeRate, formatCount, formatDifference, formatYen } from '../lib/format'

const props = defineProps<{ summary: MonthSummary }>()

// 支出の増加は赤、減少は緑(Streamlit 版の delta_color="inverse" と同じ)
const deltaClass = computed(() => {
  const d = props.summary.difference
  return d > 0 ? 'delta-up' : d < 0 ? 'delta-down' : 'delta-flat'
})
</script>

<template>
  <section class="summary-grid" aria-label="サマリー">
    <div class="card metric">
      <p class="metric-label">支出合計</p>
      <p class="metric-value" data-test="total">{{ formatYen(summary.total) }}</p>
    </div>
    <div class="card metric">
      <p class="metric-label">件数</p>
      <p class="metric-value" data-test="count">{{ formatCount(summary.count) }}</p>
    </div>
    <div class="card metric">
      <p class="metric-label">前月比</p>
      <p class="metric-value" data-test="rate">{{ formatChangeRate(summary.change_rate) }}</p>
      <template v-if="summary.change_rate !== null">
        <p class="metric-delta" :class="deltaClass" data-test="delta">{{ formatDifference(summary.difference) }}</p>
        <p class="metric-note">前月 {{ formatYen(summary.previous_total) }}</p>
      </template>
      <p v-else class="metric-note">前月の支出がないため比較できません</p>
    </div>
  </section>
</template>
