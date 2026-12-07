<script setup lang="ts">
import type { Notice } from '../composables/useNotices'

defineProps<{ items: readonly Notice[] }>()
const emit = defineEmits<{ dismiss: [id: number] }>()
</script>

<template>
  <div class="notices" aria-live="polite">
    <div v-for="n in items" :key="n.id" class="notice" :class="`notice-${n.kind}`" data-test="notice"
      :role="n.kind === 'error' ? 'alert' : 'status'">
      <span>{{ n.text }}</span>
      <button type="button" class="notice-close" aria-label="通知を閉じる" @click="emit('dismiss', n.id)">×</button>
    </div>
  </div>
</template>
