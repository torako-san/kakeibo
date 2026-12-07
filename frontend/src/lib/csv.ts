// CSV の書き出し・取り込み(純粋な関数)
import type { ImportPreview, ImportResult } from '../api/types'
import { type ExpenseFilterQuery, type ExpenseFilters, toFilterQuery } from './filters'

/** 書き出す範囲。選択は固定の ID で持つ(件数などの表示が変わっても、選択が外れない)。 */
export const EXPORT_SCOPES = [
  { id: 'filtered', label: '表示中の明細' },
  { id: 'all', label: '全件' },
] as const
export type ExportScope = (typeof EXPORT_SCOPES)[number]['id']

/** ダウンロードのファイル名。固定の形式で、サーバーや入力から来た値は使わない。 */
export function exportFileName(now: Date): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `kakeibo-${now.getFullYear()}${p(now.getMonth() + 1)}${p(now.getDate())}.csv`
}

/** 表示中の明細は、いまの絞り込み条件(ページ分けは含めない)。全件は条件なし。 */
export function exportQuery(scope: ExportScope, filters: ExpenseFilters): ExpenseFilterQuery {
  return scope === 'all' ? {} : toFilterQuery(filters)
}

export const MAX_CSV_BYTES = 5 * 1024 * 1024
/** 5MB を超えるファイルの案内(サーバーの 413 も、この文言で扱う)。 */
export const FILE_TOO_LARGE_MESSAGE = 'ファイルが大きすぎます(5MB まで)。ファイルを分けてから取り込んでください。'

export function checkFileSize(size: number): string | null {
  return size > MAX_CSV_BYTES ? FILE_TOO_LARGE_MESSAGE : null
}

/** 取り込む件数。重複は、チェックを入れたときだけ取り込む。 */
export function countToImport(preview: ImportPreview, includeDuplicates: boolean): number {
  return preview.new_count + (includeDuplicates ? preview.duplicate_count : 0)
}

/** エラーが1件でもあれば、または取り込む行が0件なら、取り込めない。 */
export function canImport(preview: ImportPreview, includeDuplicates: boolean): boolean {
  return preview.can_import && preview.errors.length === 0 && countToImport(preview, includeDuplicates) > 0
}

export function importedMessage(result: ImportResult): string {
  const skipped = result.skipped_duplicates
  return `${result.added}件を取り込みました${skipped ? `(重複 ${skipped}件は取り込んでいません)` : ''}`
}
