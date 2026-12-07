<script setup lang="ts">
// 削除の確認。対象(表示中かつ選択中の行)の件数と、各行の内容を表示する
import type { Expense } from '../api/types'
import { OTHER_COLOR } from '../lib/charts'
import { formatDate, formatYen } from '../lib/format'
import CategoryTag from './CategoryTag.vue'
import ModalDialog from './ModalDialog.vue'

defineProps<{
  open: boolean
  targets: readonly Expense[]
  colors: ReadonlyMap<number, string>
  deleting: boolean
  error: string
}>()
const emit = defineEmits<{ confirm: []; close: [] }>()
</script>

<template>
  <ModalDialog :open="open" title="支出を削除" :busy="deleting" data-test="delete-dialog" @close="emit('close')">
    <p>次の <strong>{{ targets.length }}件</strong> を削除します。この操作は元に戻せません。</p>
    <div class="delete-list">
      <table class="expense-table compact">
        <thead>
          <tr><th>日付</th><th>カテゴリ</th><th class="num">金額</th><th>メモ</th></tr>
        </thead>
        <tbody>
          <tr v-for="row in targets" :key="row.id" data-test="delete-target" :data-id="row.id">
            <td class="date">{{ formatDate(row.date) }}</td>
            <td><CategoryTag :name="row.category_name" :color="colors.get(row.category_id) ?? OTHER_COLOR" /></td>
            <td class="num amount">{{ formatYen(row.amount) }}</td>
            <td class="memo">{{ row.memo }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-if="error" class="form-error" role="alert">削除できませんでした: {{ error }}</p>
    <div class="modal-actions">
      <button type="button" class="button" :disabled="deleting" @click="emit('close')">キャンセル</button>
      <button type="button" class="button button-danger" data-test="confirm-delete" :disabled="deleting" @click="emit('confirm')">
        {{ deleting ? '削除中…' : `${targets.length}件を削除` }}
      </button>
    </div>
  </ModalDialog>
</template>
