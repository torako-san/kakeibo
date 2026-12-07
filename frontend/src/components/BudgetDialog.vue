<script setup lang="ts">
// 予算の設定ダイアログ(全体とカテゴリごと)。入力欄はすべてテキストで、文字列のまま送る
import { nextTick, ref, useId, watch } from 'vue'
import type { Category } from '../api/types'
import type { BudgetDraft } from '../lib/budgetForm'
import { budgetFieldKey } from '../lib/budgetForm'
import ModalDialog from './ModalDialog.vue'
import StatusMessage from './StatusMessage.vue'

const props = defineProps<{
  open: boolean
  status: 'loading' | 'error' | 'ready'
  loadError: string
  draft: BudgetDraft
  categories: readonly Category[]
  saving: boolean
  fieldErrors: Record<string, string>
  formError: string
}>()
const emit = defineEmits<{ submit: []; close: []; retry: [] }>()

const uid = useId()
const inputId = (key: string) => `${uid}-${key.replace('.', '-')}`
const errorId = (key: string) => `${inputId(key)}-error`

// 開いた直後は読み込み中で入力欄がないので、読み込み終えたら最初の入力欄へフォーカスを移す
const totalInput = ref<HTMLInputElement | null>(null)
watch(() => [props.open, props.status] as const, async ([open, status], old) => {
  if (open && status === 'ready' && old?.[1] !== 'ready') {
    await nextTick()
    totalInput.value?.focus()
  }
})

function onSubmit() {
  if (props.saving || props.status !== 'ready') return
  emit('submit')
}
</script>

<template>
  <ModalDialog :open="open" title="予算の設定" :busy="saving" data-test="budget-dialog" @close="emit('close')">
    <form class="form" novalidate @submit.prevent="onSubmit">
      <p class="caption">
        予算は毎月同じ金額を使います。空欄にして保存すると、その予算は削除されます(予算なし)。
        全角・¥・カンマも入力できます。1項目でも正しくないときは、何も保存しません。
      </p>

      <StatusMessage v-if="status === 'loading'" kind="loading" message="予算の設定を読み込んでいます…" />
      <div v-else-if="status === 'error'" class="form-error" role="alert">
        読み込めませんでした: {{ loadError }}
        <button type="button" class="text-button small" @click="emit('retry')">再読み込み</button>
      </div>
      <template v-else>
        <p v-if="formError" class="form-error" role="alert">{{ formError }}</p>

        <div class="field" data-field="total">
          <label :for="inputId('total')">全体の月額予算(円)</label>
          <input :id="inputId('total')" ref="totalInput" v-model="draft.total" name="total" type="text" autocomplete="off" placeholder="未設定"
            :aria-invalid="fieldErrors.total ? 'true' : undefined" :aria-describedby="fieldErrors.total ? errorId('total') : undefined" />
          <p v-if="fieldErrors.total" :id="errorId('total')" class="field-error">{{ fieldErrors.total }}</p>
        </div>

        <p class="field-group-title">カテゴリ別の月額予算(円)</p>
        <div class="budget-grid">
          <div v-for="c in categories" :key="c.id" class="field" :data-field="budgetFieldKey(c.id)">
            <label :for="inputId(budgetFieldKey(c.id))">{{ c.name }}</label>
            <input :id="inputId(budgetFieldKey(c.id))" v-model="draft.categories[c.id]" :name="`category-${c.id}`" type="text"
              autocomplete="off" placeholder="未設定"
              :aria-invalid="fieldErrors[budgetFieldKey(c.id)] ? 'true' : undefined"
              :aria-describedby="fieldErrors[budgetFieldKey(c.id)] ? errorId(budgetFieldKey(c.id)) : undefined" />
            <p v-if="fieldErrors[budgetFieldKey(c.id)]" :id="errorId(budgetFieldKey(c.id))" class="field-error">
              {{ fieldErrors[budgetFieldKey(c.id)] }}
            </p>
          </div>
        </div>
      </template>

      <div class="modal-actions">
        <button type="button" class="button" :disabled="saving" @click="emit('close')">キャンセル</button>
        <button type="submit" class="button button-primary" data-test="save-budget" :disabled="saving || status !== 'ready'">
          {{ saving ? '保存中…' : '保存' }}
        </button>
      </div>
    </form>
  </ModalDialog>
</template>
