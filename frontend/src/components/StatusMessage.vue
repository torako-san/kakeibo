<script setup lang="ts">
// 読み込み中・エラー・データなしの表示
import type { ApiError } from '../api/errors'

defineProps<{ kind: 'loading' | 'error' | 'empty'; error?: ApiError | null; message?: string }>()
const emit = defineEmits<{ retry: [] }>()
</script>

<template>
  <div v-if="kind === 'loading'" class="status status-loading" role="status">
    <span class="spinner" aria-hidden="true" />{{ message ?? '読み込み中…' }}
  </div>
  <div v-else-if="kind === 'error'" class="status status-error" role="alert">
    <p class="status-title">読み込めませんでした</p>
    <p>{{ error?.message ?? message }}</p>
    <button type="button" class="text-button" @click="emit('retry')">再読み込み</button>
  </div>
  <p v-else class="status status-empty caption">{{ message }}</p>
</template>
