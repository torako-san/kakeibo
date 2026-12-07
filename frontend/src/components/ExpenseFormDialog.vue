<script setup lang="ts">
// 支出の登録・編集ダイアログ。金額は入力された文字列のまま送る(正規化はサーバー側)
import { computed, reactive, useId, watch } from 'vue'
import type { Category, Expense, ExpenseInput } from '../api/types'
import type { FieldErrors, FormField } from '../composables/useExpenseEditor'
import ModalDialog from './ModalDialog.vue'

const props = defineProps<{
  open: boolean
  mode: 'create' | 'edit'
  initial: Expense | null
  categories: readonly Category[]
  today: string
  saving: boolean
  fieldErrors: FieldErrors
  formError: string
}>()
const emit = defineEmits<{ submit: [ExpenseInput]; close: [] }>()

const form = reactive({ date: '', amount: '', category_id: 0, memo: '' })
const uid = useId()
const ids = (field: FormField) => ({ input: `${uid}-${field}`, error: `${uid}-${field}-error` })

function init() {
  const e = props.initial
  form.date = e?.date ?? props.today
  form.amount = e ? String(e.amount) : ''
  form.category_id = e?.category_id ?? props.categories[0]?.id ?? 0
  form.memo = e?.memo ?? ''
}
watch(() => props.open, (open) => { if (open) init() }, { immediate: true })

const title = computed(() => (props.mode === 'create' ? '支出を登録' : '支出を編集'))
const saveLabel = computed(() => (props.saving ? '保存中…' : props.mode === 'create' ? '登録' : '保存'))

function onSubmit() {
  if (props.saving) return
  emit('submit', { date: form.date, amount: form.amount, category_id: form.category_id, memo: form.memo })
}
</script>

<template>
  <ModalDialog :open="open" :title="title" :busy="saving" data-test="expense-dialog" @close="emit('close')">
    <form class="form" novalidate @submit.prevent="onSubmit">
      <p v-if="formError" class="form-error" role="alert">{{ formError }}</p>

      <div class="field" data-field="date">
        <label :for="ids('date').input">日付</label>
        <input :id="ids('date').input" v-model="form.date" name="date" type="date" :aria-invalid="fieldErrors.date ? 'true' : undefined" :aria-describedby="fieldErrors.date ? ids('date').error : undefined" />
        <p v-if="fieldErrors.date" :id="ids('date').error" class="field-error">{{ fieldErrors.date }}</p>
      </div>

      <div class="field" data-field="amount">
        <label :for="ids('amount').input">金額(円)</label>
        <input :id="ids('amount').input" v-model="form.amount" name="amount" type="text" autocomplete="off"
          placeholder="例: 1200" :aria-invalid="fieldErrors.amount ? 'true' : undefined" :aria-describedby="fieldErrors.amount ? ids('amount').error : undefined" />
        <p v-if="fieldErrors.amount" :id="ids('amount').error" class="field-error">{{ fieldErrors.amount }}</p>
      </div>

      <div class="field" data-field="category_id">
        <label :for="ids('category_id').input">カテゴリ</label>
        <select :id="ids('category_id').input" v-model.number="form.category_id" name="category_id" :aria-invalid="fieldErrors.category_id ? 'true' : undefined" :aria-describedby="fieldErrors.category_id ? ids('category_id').error : undefined">
          <option v-for="c in categories" :key="c.id" :value="c.id">{{ c.name }}</option>
        </select>
        <p v-if="fieldErrors.category_id" :id="ids('category_id').error" class="field-error">{{ fieldErrors.category_id }}</p>
      </div>

      <div class="field" data-field="memo">
        <label :for="ids('memo').input">メモ</label>
        <input :id="ids('memo').input" v-model="form.memo" name="memo" type="text" autocomplete="off" :aria-invalid="fieldErrors.memo ? 'true' : undefined" :aria-describedby="fieldErrors.memo ? ids('memo').error : undefined" />
        <p v-if="fieldErrors.memo" :id="ids('memo').error" class="field-error">{{ fieldErrors.memo }}</p>
      </div>

      <div class="modal-actions">
        <button type="button" class="button" :disabled="saving" @click="emit('close')">キャンセル</button>
        <button type="submit" class="button button-primary" data-test="save" :disabled="saving">{{ saveLabel }}</button>
      </div>
    </form>
  </ModalDialog>
</template>
