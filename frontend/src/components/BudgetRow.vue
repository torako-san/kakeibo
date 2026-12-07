<script setup lang="ts">
import { computed } from 'vue'
import type { BudgetStatus } from '../api/types'
import { budgetLeftText, budgetTone, progressWidth } from '../lib/budget'
import { formatPercent, formatYen } from '../lib/format'

const props = defineProps<{ name: string; status: BudgetStatus }>()

const tone = computed(() => budgetTone(props.status))
const amounts = computed(() =>
  props.status.budget === null ? formatYen(props.status.spent) : `${formatYen(props.status.spent)} / ${formatYen(props.status.budget)}`)
</script>

<template>
  <div class="budget-row" :class="`tone-${tone}`" :data-tone="tone">
    <div class="budget-head">
      <span class="budget-name">{{ name }}</span>
      <span class="budget-amounts">{{ amounts }}</span>
    </div>
    <div class="budget-bar" role="progressbar" :aria-label="name" aria-valuemin="0" aria-valuemax="100"
      :aria-valuenow="Math.min(status.percent ?? 0, 100)">
      <div class="budget-fill" :style="{ width: progressWidth(status.progress) }" />
    </div>
    <div class="budget-foot">
      <span>{{ formatPercent(status.percent) }}</span>
      <span class="budget-left">{{ budgetLeftText(status) }}</span>
    </div>
  </div>
</template>
