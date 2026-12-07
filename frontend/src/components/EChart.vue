<script setup lang="ts">
// ECharts の共通部品。ECharts 本体は動的 import で別チャンクにし、大きさの変化に追従する
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { ECharts } from '../lib/echarts'
import type { ChartOption } from '../lib/charts'

const props = defineProps<{ option: ChartOption; height: number; label: string }>()
const el = ref<HTMLDivElement | null>(null)
let chart: ECharts | null = null
let observer: ResizeObserver | null = null
let disposed = false

onMounted(async () => {
  const { init } = await import('../lib/echarts')
  if (disposed || !el.value) return
  chart = init(el.value, undefined, { renderer: 'canvas' })
  chart.setOption(props.option)
  observer = new ResizeObserver(() => chart?.resize())
  observer.observe(el.value)
})
watch(() => props.option, (option) => chart?.setOption(option, { notMerge: true }))
onBeforeUnmount(() => {
  disposed = true
  observer?.disconnect()
  chart?.dispose()
  chart = null
})
</script>

<template>
  <div ref="el" class="chart" role="img" :aria-label="label" :style="{ height: `${height}px` }" />
</template>
