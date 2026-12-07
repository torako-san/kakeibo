// CSV の取り込み(ファイルを選ぶ → プレビュー → 取り込み の2段階)
import { computed, ref, shallowRef } from 'vue'
import { api } from '../api/client'
import { ApiRequestError, MESSAGES } from '../api/errors'
import type { ImportPreview } from '../api/types'
import { FILE_TOO_LARGE_MESSAGE, canImport as previewCanImport, checkFileSize, countToImport, importedMessage } from '../lib/csv'

export type ImportPhase = 'idle' | 'previewing' | 'ready' | 'importing'

/** エラーを画面に出す文にする。413 は、画面の事前チェックと同じ文言にする。 */
function describe(e: unknown): string {
  if (!(e instanceof ApiRequestError)) return MESSAGES.server
  const error = e.error
  if (error.kind === 'too_large') return FILE_TOO_LARGE_MESSAGE
  if (error.kind === 'validation') {
    return error.fields.file ?? error.fields.rows ?? Object.values(error.fields)[0] ?? error.message
  }
  return error.message
}

export function useCsvImport({ onImported }: { onImported: (message: string) => void }) {
  const open = ref(false)
  const phase = ref<ImportPhase>('idle')
  const file = shallowRef<File | null>(null)
  const preview = shallowRef<ImportPreview | null>(null)
  const error = ref('')
  /** 既存と重複する行も取り込むか(初期状態では取り込まない)。 */
  const includeDuplicates = ref(false)
  let token = 0 // 最後に選んだファイルのプレビューだけを使う

  const fileName = computed(() => file.value?.name ?? '')
  const toImport = computed(() => (preview.value ? countToImport(preview.value, includeDuplicates.value) : 0))
  const canImport = computed(() => phase.value === 'ready' && preview.value !== null
    && previewCanImport(preview.value, includeDuplicates.value))

  function reset() {
    token++
    phase.value = 'idle'
    file.value = null
    preview.value = null
    error.value = ''
    includeDuplicates.value = false
  }

  async function selectFile(selected: File | null): Promise<void> {
    if (phase.value === 'importing') return
    reset()
    const mine = token
    file.value = selected
    if (!selected) return
    const tooLarge = checkFileSize(selected.size)
    if (tooLarge) {
      error.value = tooLarge // 送らずに案内する
      return
    }
    phase.value = 'previewing'
    try {
      const result = await api.previewCsv(selected)
      if (mine !== token) return
      preview.value = result
      phase.value = 'ready'
    } catch (e) {
      if (mine !== token) return
      phase.value = 'idle'
      error.value = describe(e)
    }
  }

  async function runImport(): Promise<void> {
    if (!canImport.value || !file.value) return // 二重送信・エラーありの取り込みを防ぐ
    phase.value = 'importing'
    error.value = ''
    try {
      const result = await api.importCsv(file.value, includeDuplicates.value)
      reset()
      open.value = false
      onImported(importedMessage(result))
    } catch (e) {
      phase.value = 'ready'
      error.value = describe(e)
    }
  }

  function openDialog() {
    reset()
    open.value = true
  }

  function close() {
    if (phase.value === 'importing') return
    reset()
    open.value = false
  }

  return { open, phase, file, fileName, preview, error, includeDuplicates, toImport, canImport, selectFile, runImport, openDialog, close }
}
