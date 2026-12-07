// 予算の設定ダイアログの状態と保存の処理
import { type Ref, reactive, ref } from 'vue'
import { api } from '../api/client'
import { ApiRequestError, MESSAGES } from '../api/errors'
import type { Category } from '../api/types'
import { type BudgetDraft, budgetSavedMessage, draftFromSettings, toBudgetInput } from '../lib/budgetForm'
import type { YearMonth } from '../lib/month'

type Options = {
  month: Ref<YearMonth>
  categories: Ref<readonly Category[]>
  onSaved: (message: string) => void
}

export function useBudgetEditor({ month, categories, onSaved }: Options) {
  const open = ref(false)
  const status = ref<'loading' | 'error' | 'ready'>('loading')
  const loadError = ref('')
  const draft = reactive<BudgetDraft>({ total: '', categories: {} })
  const saving = ref(false)
  /** 項目ごとのエラー({"total": 理由, "categories.7": 理由})。 */
  const fieldErrors = ref<Record<string, string>>({})
  const formError = ref('')
  let loadToken = 0

  function resetErrors() {
    fieldErrors.value = {}
    formError.value = ''
  }

  /** 開いて、いまの設定を読み込む。 */
  async function openDialog(): Promise<void> {
    const token = ++loadToken
    open.value = true
    resetErrors()
    status.value = 'loading'
    loadError.value = ''
    try {
      const settings = await api.budgets()
      if (token !== loadToken) return
      const next = draftFromSettings(settings, categories.value)
      draft.total = next.total
      draft.categories = next.categories
      status.value = 'ready'
    } catch (e) {
      if (token !== loadToken) return
      status.value = 'error'
      loadError.value = e instanceof ApiRequestError ? e.error.message : MESSAGES.server
    }
  }

  function close() {
    if (saving.value) return
    loadToken++
    open.value = false
  }

  async function submit(): Promise<void> {
    if (saving.value || !open.value || status.value !== 'ready') return // 二重送信を防ぐ
    saving.value = true
    resetErrors()
    const sent: BudgetDraft = { total: draft.total, categories: { ...draft.categories } }
    try {
      const saved = await api.updateBudgets(toBudgetInput(sent), month.value)
      saving.value = false
      open.value = false
      onSaved(budgetSavedMessage(sent, saved, categories.value))
    } catch (e) {
      saving.value = false
      const error = e instanceof ApiRequestError ? e.error : null
      if (error?.kind === 'validation') {
        fieldErrors.value = { ...error.fields }
        formError.value = `${error.message}。赤字の項目を直してください(何も保存していません)`
        return
      }
      formError.value = error?.message ?? MESSAGES.server
    }
  }

  return { open, status, loadError, draft, saving, fieldErrors, formError, openDialog, close, submit }
}
