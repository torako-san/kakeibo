<script setup lang="ts">
import { computed } from 'vue'
import { type YearMonth, isSameMonth, monthLabel, shiftMonth } from '../lib/month'

const props = defineProps<{ month: YearMonth; today: YearMonth }>()
const emit = defineEmits<{ 'update:month': [YearMonth] }>()

const label = computed(() => monthLabel(props.month))
const isThisMonth = computed(() => isSameMonth(props.month, props.today))
</script>

<template>
  <nav class="month-nav" aria-label="月の切り替え">
    <button type="button" class="icon-button" aria-label="前月" title="前月" @click="emit('update:month', shiftMonth(month, -1))">◀</button>
    <h2 class="month-label" data-test="month-label" aria-live="polite">{{ label }}</h2>
    <button type="button" class="icon-button" aria-label="次月" title="次月" @click="emit('update:month', shiftMonth(month, 1))">▶</button>
    <button type="button" class="text-button" data-test="this-month" :disabled="isThisMonth" @click="emit('update:month', today)">今月</button>
  </nav>
</template>
