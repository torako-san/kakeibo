// 削除の確認ダイアログの状態と削除の処理
import { ref, shallowRef } from 'vue'
import { api } from '../api/client'
import { ApiRequestError, MESSAGES } from '../api/errors'
import type { Expense } from '../api/types'
import { deletedMessage } from '../lib/notices'

export function useDeleteFlow({ onDeleted }: { onDeleted: (message: string) => void }) {
  const open = ref(false)
  /** 確認ダイアログを開いた時点の、表示中かつ選択中の行。削除するのはこの行だけ。 */
  const targets = shallowRef<readonly Expense[]>([])
  const deleting = ref(false)
  const error = ref('')

  function openFor(rows: readonly Expense[]) {
    if (rows.length === 0) return
    targets.value = [...rows]
    error.value = ''
    open.value = true
  }

  function close() {
    if (deleting.value) return
    open.value = false
  }

  async function confirm(): Promise<void> {
    if (deleting.value || !open.value) return
    deleting.value = true
    error.value = ''
    const ids = targets.value.map((r) => r.id)
    try {
      const result = await api.bulkDelete(ids)
      deleting.value = false
      open.value = false
      onDeleted(deletedMessage(ids.length, result.deleted))
    } catch (e) {
      // サーバー側は1トランザクションなので、失敗したら1件も削除されていない
      deleting.value = false
      error.value = e instanceof ApiRequestError ? e.error.message : MESSAGES.server
    }
  }

  return { open, targets, deleting, error, openFor, close, confirm }
}
