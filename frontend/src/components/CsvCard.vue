<script setup lang="ts">
// CSV の書き出し(範囲を選んでダウンロード)と、取り込みダイアログを開くボタン
import { ref, useId } from 'vue'
import { EXPORT_SCOPES, type ExportScope } from '../lib/csv'

const props = defineProps<{ filteredCount: number; allCount: number | null; downloading: boolean; error: string }>()
const emit = defineEmits<{ download: [ExportScope]; openImport: [] }>()

// 選択は固定の ID で持つ。件数(表示の文字)が変わっても、選んだ範囲は変わらない
const scope = ref<ExportScope>('filtered')
const uid = useId()

function label(id: ExportScope): string {
  if (id === 'filtered') return `表示中の明細(${props.filteredCount}件)`
  return props.allCount === null ? '全件' : `全件(${props.allCount}件)`
}
</script>

<template>
  <section class="card" data-test="csv-card" :aria-labelledby="`${uid}-title`">
    <h3 :id="`${uid}-title`" class="card-title">CSV</h3>
    <div class="csv-grid">
      <fieldset class="csv-export">
        <legend class="filter-label">書き出す範囲</legend>
        <div class="radios">
          <label v-for="s in EXPORT_SCOPES" :key="s.id" class="radio">
            <input v-model="scope" type="radio" :name="`${uid}-scope`" :value="s.id" />
            <span>{{ label(s.id) }}</span>
          </label>
        </div>
        <button type="button" class="button" data-test="download-csv" :disabled="downloading" @click="emit('download', scope)">
          {{ downloading ? '準備中…' : 'CSVをダウンロード' }}
        </button>
        <p v-if="error" class="form-error" role="alert">書き出せませんでした: {{ error }}</p>
      </fieldset>
      <div class="csv-import">
        <p class="caption">CSV から支出をまとめて登録します。取り込む前に内容を確認できます。</p>
        <button type="button" class="button" data-test="open-import" @click="emit('openImport')">CSVを取り込む…</button>
      </div>
    </div>
  </section>
</template>
