// CSV の書き出し(ダウンロード)
import { ref } from 'vue'
import { api } from '../api/client'
import { ApiRequestError, MESSAGES } from '../api/errors'
import { type ExportScope, exportFileName, exportQuery } from '../lib/csv'
import type { ExpenseFilters } from '../lib/filters'

export function useCsvExport() {
  const downloading = ref(false)
  const error = ref('')

  async function download(scope: ExportScope, filters: ExpenseFilters): Promise<void> {
    if (downloading.value) return
    downloading.value = true
    error.value = ''
    let url: string | null = null
    try {
      const blob = await api.exportCsv(exportQuery(scope, filters))
      url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      // ファイル名は固定の形式(サーバーの Content-Disposition や入力の値は使わない)
      link.download = exportFileName(new Date())
      link.hidden = true
      document.body.append(link)
      try {
        link.click()
      } finally {
        link.remove()
      }
    } catch (e) {
      error.value = e instanceof ApiRequestError ? e.error.message : MESSAGES.server
    } finally {
      downloading.value = false
      // 一時 URL は必ず解放する(ダウンロードの開始を待ってから)
      if (url !== null) {
        const used = url
        setTimeout(() => URL.revokeObjectURL(used), 0)
      }
    }
  }

  return { downloading, error, download }
}
