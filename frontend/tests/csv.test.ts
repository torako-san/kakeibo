import { describe, expect, it } from 'vitest'
import {
  EXPORT_SCOPES, FILE_TOO_LARGE_MESSAGE, MAX_CSV_BYTES, canImport, checkFileSize, countToImport, exportFileName,
  exportQuery, importedMessage,
} from '../src/lib/csv'
import type { ImportPreview } from '../src/api/types'

const preview = (over: Partial<ImportPreview> = {}): ImportPreview => ({
  encoding: 'UTF-8', valid_count: 3, new_count: 2, duplicate_count: 1, errors: [], head: [], can_import: true, ...over,
})

describe('書き出し', () => {
  it('範囲の選択肢は固定の ID', () => {
    expect(EXPORT_SCOPES.map((s) => s.id)).toEqual(['filtered', 'all'])
  })
  it('ファイル名は固定の形式(サーバーや入力の値を使わない)', () => {
    expect(exportFileName(new Date(2026, 11, 7, 23, 59))).toBe('kakeibo-20261207.csv')
    expect(exportFileName(new Date(2027, 0, 5))).toBe('kakeibo-20270105.csv')
  })
  it('表示中の明細は絞り込み条件だけ(ページ分けは含めない)。全件は条件なし', () => {
    const filters = { keyword: ' ランチ ', categoryIds: [3, 1], start: '2026-12-01', end: '2026-12-31' }
    expect(exportQuery('filtered', filters)).toEqual({ keyword: 'ランチ', category_ids: [1, 3], start: '2026-12-01', end: '2026-12-31' })
    expect(exportQuery('all', filters)).toEqual({})
  })
})

describe('取り込み', () => {
  it('5MB を超えるファイルは、送る前に案内する', () => {
    expect(MAX_CSV_BYTES).toBe(5 * 1024 * 1024)
    expect(checkFileSize(MAX_CSV_BYTES)).toBeNull()
    expect(checkFileSize(MAX_CSV_BYTES + 1)).toBe(FILE_TOO_LARGE_MESSAGE)
    expect(FILE_TOO_LARGE_MESSAGE).toContain('5MB')
  })
  it('重複は、初期状態では取り込まない', () => {
    expect(countToImport(preview(), false)).toBe(2)
    expect(countToImport(preview(), true)).toBe(3)
  })
  it('エラーが1件でもあれば取り込めない', () => {
    expect(canImport(preview({ can_import: false, errors: [{ line: 3, reasons: ['x'] }] }), true)).toBe(false)
  })
  it('取り込む行が0件なら取り込めない(重複だけのときは、チェックを入れると取り込める)', () => {
    const dupOnly = preview({ new_count: 0, duplicate_count: 2, valid_count: 2 })
    expect(canImport(dupOnly, false)).toBe(false)
    expect(canImport(dupOnly, true)).toBe(true)
    expect(canImport(preview(), false)).toBe(true)
  })
  it('取り込み結果の文言(Streamlit 版と同じ)', () => {
    expect(importedMessage({ added: 5, skipped_duplicates: 0 })).toBe('5件を取り込みました')
    expect(importedMessage({ added: 2, skipped_duplicates: 3 })).toBe('2件を取り込みました(重複 3件は取り込んでいません)')
  })
})
