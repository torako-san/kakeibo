<script setup lang="ts">
// カテゴリ別・月別推移をタブで切り替える(Streamlit 版と同じ)
import { ref, useId } from 'vue'

const tabs = [{ key: 'category', label: 'カテゴリ別' }, { key: 'trend', label: '月別推移' }] as const
type TabKey = (typeof tabs)[number]['key']
const active = ref<TabKey>('category')
const uid = useId()
</script>

<template>
  <section class="card">
    <div class="tabs" role="tablist" aria-label="グラフ">
      <button v-for="t in tabs" :id="`${uid}-${t.key}`" :key="t.key" type="button" role="tab" class="tab"
        :aria-selected="active === t.key" :aria-controls="`${uid}-${t.key}-panel`" @click="active = t.key">{{ t.label }}</button>
    </div>
    <div :id="`${uid}-${active}-panel`" role="tabpanel" :aria-labelledby="`${uid}-${active}`" class="tab-panel">
      <slot v-if="active === 'category'" name="category" />
      <slot v-else name="trend" />
    </div>
  </section>
</template>
