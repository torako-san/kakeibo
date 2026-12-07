<script setup lang="ts">
import { computed } from 'vue'
import type { Category, CategoryTotal } from '../api/types'
import { categoryColors, donutOption, toDonutData } from '../lib/charts'
import { formatYen } from '../lib/format'
import EChart from './EChart.vue'
import StatusMessage from './StatusMessage.vue'

const props = defineProps<{ totals: CategoryTotal[]; categories: Category[]; total: number }>()

const items = computed(() => toDonutData(props.totals, categoryColors(props.categories)))
const option = computed(() => donutOption(items.value, formatYen(props.total)))
</script>

<template>
  <div>
    <StatusMessage v-if="items.length === 0" kind="empty" message="この月の支出はまだありません。" />
    <EChart v-else :option="option" :height="340" label="カテゴリ別の支出のドーナツグラフ" />
  </div>
</template>
