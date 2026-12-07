// 登録・編集ダイアログの状態と保存の処理
import { ref, shallowRef } from 'vue'
import { api } from '../api/client'
import { ApiRequestError, MESSAGES } from '../api/errors'
import type { Expense, ExpenseInput } from '../api/types'
import { savedMessage } from '../lib/notices'

/** ダイアログの入力欄に対応する項目(それ以外の項目のエラーは、ダイアログ上部にまとめて出す)。 */
export const FORM_FIELDS = ['date', 'amount', 'category_id', 'memo'] as const
export type FormField = (typeof FORM_FIELDS)[number]
export type FieldErrors = Partial<Record<FormField, string>>

type Options = {
  /** 保存に成功した(通知の文言を渡す)。 */
  onSaved: (message: string) => void
  /** 編集の対象が、既に削除されていた(404)。 */
  onGone: () => void
}

export function useExpenseEditor({ onSaved, onGone }: Options) {
  const open = ref(false)
  const mode = ref<'create' | 'edit'>('create')
  const target = shallowRef<Expense | null>(null)
  const saving = ref(false)
  const fieldErrors = ref<FieldErrors>({})
  const formError = ref('')

  function reset() {
    fieldErrors.value = {}
    formError.value = ''
  }

  function openCreate() {
    mode.value = 'create'
    target.value = null
    reset()
    open.value = true
  }

  function openEdit(expense: Expense) {
    mode.value = 'edit'
    target.value = expense
    reset()
    open.value = true
  }

  function close() {
    if (saving.value) return
    open.value = false
  }

  async function submit(input: ExpenseInput): Promise<void> {
    if (saving.value || !open.value) return // 二重送信を防ぐ
    saving.value = true
    reset()
    const editing = mode.value === 'edit' ? target.value : null
    try {
      const saved = editing ? await api.updateExpense(editing.id, input) : await api.createExpense(input)
      saving.value = false
      open.value = false
      onSaved(savedMessage(editing ? 'update' : 'create', saved, input.amount))
    } catch (e) {
      saving.value = false
      const error = e instanceof ApiRequestError ? e.error : null
      if (error?.kind === 'not_found' && editing) {
        open.value = false
        onGone()
        return
      }
      if (error?.kind === 'validation') {
        const fields: FieldErrors = {}
        const others: string[] = []
        for (const [key, reason] of Object.entries(error.fields)) {
          if ((FORM_FIELDS as readonly string[]).includes(key)) fields[key as FormField] = reason
          else others.push(reason)
        }
        fieldErrors.value = fields
        formError.value = [error.message, ...others].join(' / ')
        return
      }
      formError.value = error?.message ?? MESSAGES.server
    }
  }

  return { open, mode, target, saving, fieldErrors, formError, openCreate, openEdit, close, submit }
}
