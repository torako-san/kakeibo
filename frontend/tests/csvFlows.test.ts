import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useCsvImport } from '../src/composables/useCsvImport'
import { useCsvExport } from '../src/composables/useCsvExport'
import { FILE_TOO_LARGE_MESSAGE } from '../src/lib/csv'

const NASTY = '<script>alert(1)</script><b>x</b>'
const okPreview = {
  encoding: 'Shift_JIS', valid_count: 3, new_count: 2, duplicate_count: 1, errors: [], can_import: true,
  head: [{ line: 2, date: '2026-12-01', amount: 100, category_id: 1, category_name: '食費', memo: NASTY, duplicate: false }],
}
const errorPreview = { ...okPreview, can_import: false, errors: [{ line: 3, reasons: ['存在しないカテゴリです'] }] }

function respond(status: number, body: unknown, type = 'application/json') {
  return new Response(typeof body === 'string' ? body : JSON.stringify(body), { status, headers: { 'Content-Type': type } })
}
function mockFetch(...responses: Response[]) {
  const fn = vi.fn(async (_url: string, _init?: RequestInit) => responses.shift() ?? respond(500, { message: 'x' }))
  vi.stubGlobal('fetch', fn)
  return fn
}
const csvFile = (text = '日付,金額,カテゴリ,メモ\n2026-12-01,100,食費,x\n', name = 'data.csv') => new File([text], name, { type: 'text/csv' })
afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks() })

describe('useCsvImport', () => {
  it('ファイルを選ぶと、POST /api/csv/preview でプレビューする(X-Kakeibo-Client 付き、multipart)', async () => {
    const fetch = mockFetch(respond(200, okPreview))
    const imp = useCsvImport({ onImported: vi.fn() })
    await imp.selectFile(csvFile())
    const [url, init] = fetch.mock.calls[0]!
    expect(url).toBe('/api/csv/preview')
    expect(init!.method).toBe('POST')
    expect(new Headers(init!.headers).get('X-Kakeibo-Client')).toBe('web')
    expect(new Headers(init!.headers).has('Content-Type')).toBe(false) // boundary はブラウザが付ける
    expect((init!.body as FormData).get('file')).toBeInstanceOf(File)
    expect(imp.phase.value).toBe('ready')
    expect(imp.preview.value?.encoding).toBe('Shift_JIS')
    expect(imp.toImport.value).toBe(2)
    expect(imp.canImport.value).toBe(true)
  })
  it('エラーありのプレビューでは取り込めない', async () => {
    const fetch = mockFetch(respond(200, errorPreview))
    const imp = useCsvImport({ onImported: vi.fn() })
    await imp.selectFile(csvFile())
    expect(imp.canImport.value).toBe(false)
    imp.includeDuplicates.value = true
    expect(imp.canImport.value).toBe(false)
    await imp.runImport()
    expect(fetch).toHaveBeenCalledTimes(1)
  })
  it('重複を取り込むチェック', async () => {
    mockFetch(respond(200, okPreview))
    const imp = useCsvImport({ onImported: vi.fn() })
    await imp.selectFile(csvFile())
    imp.includeDuplicates.value = true
    expect(imp.toImport.value).toBe(3)
  })
  it('5MB を超えるファイルは送らずに案内する', async () => {
    const fetch = mockFetch()
    const imp = useCsvImport({ onImported: vi.fn() })
    const big = csvFile()
    Object.defineProperty(big, 'size', { value: 5 * 1024 * 1024 + 1 })
    await imp.selectFile(big)
    expect(fetch).not.toHaveBeenCalled()
    expect(imp.error.value).toBe(FILE_TOO_LARGE_MESSAGE)
    expect(imp.phase.value).toBe('idle')
  })
  it('サーバーの 413 も、同じ文言で扱う', async () => {
    mockFetch(respond(413, { message: '送信するデータが大きすぎます(5MB まで)' }))
    const imp = useCsvImport({ onImported: vi.fn() })
    await imp.selectFile(csvFile())
    expect(imp.error.value).toBe(FILE_TOO_LARGE_MESSAGE)
  })
  it('ファイル全体の問題(422 file)は、その理由を表示する', async () => {
    mockFetch(respond(422, { message: '入力内容を確認してください', errors: { file: '列「日付」がありません' } }))
    const imp = useCsvImport({ onImported: vi.fn() })
    await imp.selectFile(csvFile())
    expect(imp.error.value).toBe('列「日付」がありません')
    expect(imp.preview.value).toBeNull()
  })
  it('取り込み: include_duplicates を送り、成功したら通知して状態を戻す', async () => {
    const fetch = mockFetch(respond(200, okPreview), respond(200, { added: 3, skipped_duplicates: 0 }))
    const onImported = vi.fn()
    const imp = useCsvImport({ onImported })
    await imp.selectFile(csvFile())
    imp.includeDuplicates.value = true
    await imp.runImport()
    const [url, init] = fetch.mock.calls[1]!
    expect(url).toBe('/api/csv/import')
    expect((init!.body as FormData).get('include_duplicates')).toBe('true')
    expect(onImported).toHaveBeenCalledWith('3件を取り込みました')
    expect(imp.preview.value).toBeNull()
    expect(imp.phase.value).toBe('idle')
  })
  it('取り込み中は二重に送らない', async () => {
    const fetch = mockFetch(respond(200, okPreview))
    const imp = useCsvImport({ onImported: vi.fn() })
    await imp.selectFile(csvFile())
    let release!: () => void
    fetch.mockImplementationOnce(() => new Promise((r) => { release = () => r(respond(200, { added: 2, skipped_duplicates: 1 })) }))
    const first = imp.runImport()
    expect(imp.phase.value).toBe('importing')
    await imp.runImport()
    release()
    await first
    expect(fetch).toHaveBeenCalledTimes(2)
  })
  it('取り込みに失敗したら、エラーを表示し、プレビューは残す', async () => {
    mockFetch(respond(200, okPreview), respond(500, { message: 'データベースの処理に失敗しました。変更は保存されていません。' }))
    const onImported = vi.fn()
    const imp = useCsvImport({ onImported })
    await imp.selectFile(csvFile())
    await imp.runImport()
    expect(imp.error.value).toContain('変更は保存されていません')
    expect(imp.phase.value).toBe('ready')
    expect(onImported).not.toHaveBeenCalled()
  })
})

describe('useCsvExport', () => {
  let created: string[]
  let revoked: string[]
  beforeEach(() => {
    created = []
    revoked = []
    URL.createObjectURL = vi.fn(() => { const u = `blob:test-${created.length}`; created.push(u); return u })
    URL.revokeObjectURL = vi.fn((u: string) => { revoked.push(u) })
    vi.useFakeTimers({ toFake: ['setTimeout', 'Date'], now: new Date(2026, 11, 7, 9, 0) })
  })
  afterEach(() => vi.useRealTimers())

  it('表示中の明細: 絞り込み条件で GET /api/csv/export し、固定のファイル名でダウンロードして URL を解放する', async () => {
    const fetch = mockFetch(new Response('﻿日付,金額\r\n', {
      status: 200, headers: { 'Content-Type': 'text/csv', 'Content-Disposition': 'attachment; filename="../../evil<b>.csv"' },
    }))
    const clicks: { download: string; href: string }[] = []
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      clicks.push({ download: this.download, href: this.href })
    })
    const exp = useCsvExport()
    await exp.download('filtered', { keyword: '', categoryIds: [3], start: '2026-12-01', end: '2026-12-31' })
    expect(fetch.mock.calls[0]![0]).toBe('/api/csv/export?category_ids=3&start=2026-12-01&end=2026-12-31')
    expect(clicks).toEqual([{ download: 'kakeibo-20261207.csv', href: 'blob:test-0' }])
    await vi.runAllTimersAsync()
    expect(revoked).toEqual(['blob:test-0'])
    expect(document.querySelector('a[download]')).toBeNull() // 一時的なリンクは残さない
  })
  it('全件は条件なし', async () => {
    const fetch = mockFetch(new Response('x', { status: 200, headers: { 'Content-Type': 'text/csv' } }))
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    await useCsvExport().download('all', { keyword: 'a', categoryIds: [1], start: '2026-12-01', end: '' })
    expect(fetch.mock.calls[0]![0]).toBe('/api/csv/export')
  })
  it('失敗したらエラーを持ち、URL は作らない', async () => {
    mockFetch(respond(500, { message: 'サーバーでエラーが発生しました' }))
    const exp = useCsvExport()
    await exp.download('all', { keyword: '', categoryIds: [], start: '', end: '' })
    expect(exp.error.value).toBe('サーバーでエラーが発生しました')
    expect(created).toEqual([])
    expect(exp.downloading.value).toBe(false)
  })
})
