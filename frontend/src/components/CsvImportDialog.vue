<script setup lang="ts">
// CSV の取り込みダイアログ(ファイルを選ぶ → プレビュー → 取り込み)。
// ファイルの内容・ファイル名・エラーは、すべてテキストとして表示する
import { computed, useId } from 'vue'
import type { ImportPreview } from '../api/types'
import type { ImportPhase } from '../composables/useCsvImport'
import { formatDate, formatYen } from '../lib/format'
import ModalDialog from './ModalDialog.vue'
import StatusMessage from './StatusMessage.vue'

const props = defineProps<{
  open: boolean
  phase: ImportPhase
  fileName: string
  preview: ImportPreview | null
  error: string
  includeDuplicates: boolean
  toImport: number
  canImport: boolean
}>()
const emit = defineEmits<{ select: [File | null]; import: []; close: []; 'update:includeDuplicates': [boolean] }>()

const uid = useId()
const busy = computed(() => props.phase === 'previewing' || props.phase === 'importing')

function onChange(e: Event) {
  const input = e.target as HTMLInputElement
  emit('select', input.files?.[0] ?? null)
  input.value = '' // 同じファイルを選び直せるように
}
const checked = (e: Event) => (e.target as HTMLInputElement).checked
</script>

<template>
  <ModalDialog :open="open" title="CSVの取り込み" :busy="phase === 'importing'" data-test="import-dialog" class="modal-wide"
    @close="emit('close')">
    <p class="caption">
      1行目に列名「日付,金額,カテゴリ,メモ」が必要です(メモは省略可)。日付は YYYY-MM-DD / YYYY/MM/DD、
      文字コードは UTF-8 / Shift_JIS、5MB・10,000行まで。カテゴリは既存の名前と完全に一致するものだけ取り込めます。
    </p>
    <div class="field">
      <label :for="`${uid}-file`">CSVファイル</label>
      <input :id="`${uid}-file`" type="file" accept=".csv,text/csv" :disabled="busy" @change="onChange" />
      <p v-if="fileName" class="caption file-name">選択中: {{ fileName }}</p>
    </div>

    <StatusMessage v-if="phase === 'previewing'" kind="loading" message="ファイルの内容を確認しています…" />
    <p v-if="error" class="form-error" role="alert">{{ error }}</p>

    <template v-if="preview">
      <div class="mini-metrics">
        <div class="mini-metric" data-test="count-import"><span>取り込み予定</span><strong>{{ toImport }}件</strong></div>
        <div class="mini-metric" data-test="count-duplicate"><span>重複</span><strong>{{ preview.duplicate_count }}件</strong></div>
        <div class="mini-metric" data-test="count-error" :class="{ bad: preview.errors.length > 0 }">
          <span>エラー</span><strong>{{ preview.errors.length }}件</strong>
        </div>
      </div>
      <p class="caption">文字コード: {{ preview.encoding }}</p>
      <label class="checkbox">
        <input type="checkbox" data-test="include-duplicates" :checked="includeDuplicates"
          :disabled="preview.duplicate_count === 0 || busy" @change="emit('update:includeDuplicates', checked($event))" />
        <span>既存と重複している{{ preview.duplicate_count }}件も取り込む(日付・金額・カテゴリ・メモがすべて同じ支出が、既にある行)</span>
      </label>

      <template v-if="preview.errors.length">
        <p class="form-error">エラーの行があるため取り込めません。CSV を直してから、もう一度選んでください。</p>
        <div class="table-wrap short">
          <table class="expense-table compact fluid">
            <thead><tr><th class="num">行</th><th>内容</th></tr></thead>
            <tbody>
              <tr v-for="e in preview.errors" :key="e.line" data-test="error-row">
                <td class="num">{{ e.line }}</td>
                <td class="memo">{{ e.reasons.join(' / ') }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>

      <template v-if="preview.head.length">
        <p class="field-group-title">プレビュー(先頭{{ preview.head.length }}件)</p>
        <div class="table-wrap short">
          <table class="expense-table compact">
            <thead>
              <tr><th class="num">行</th><th>日付</th><th>カテゴリ</th><th>メモ</th><th class="num">金額</th><th>状態</th></tr>
            </thead>
            <tbody>
              <tr v-for="r in preview.head" :key="r.line" data-test="preview-row">
                <td class="num">{{ r.line }}</td>
                <td class="date">{{ formatDate(r.date) }}</td>
                <td>{{ r.category_name }}</td>
                <td class="memo">{{ r.memo }}</td>
                <td class="num amount">{{ formatYen(r.amount) }}</td>
                <td class="state" :class="r.duplicate ? 'state-dup' : 'state-new'">{{ r.duplicate ? '重複' : '新規' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
      <StatusMessage v-else-if="!preview.errors.length" kind="empty" message="取り込める行がありません。" />
    </template>

    <div class="modal-actions">
      <button type="button" class="button" :disabled="phase === 'importing'" @click="emit('close')">閉じる</button>
      <button type="button" class="button button-primary" data-test="run-import" :disabled="!canImport || phase !== 'ready'"
        @click="emit('import')">
        {{ phase === 'importing' ? '取り込み中…' : `${toImport}件を取り込む` }}
      </button>
    </div>
  </ModalDialog>
</template>
