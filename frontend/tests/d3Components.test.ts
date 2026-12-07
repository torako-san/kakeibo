import { describe, expect, it } from 'vitest'
import { reactive } from 'vue'
import { mount } from '@vue/test-utils'
import BudgetDialog from '../src/components/BudgetDialog.vue'
import CsvCard from '../src/components/CsvCard.vue'
import CsvImportDialog from '../src/components/CsvImportDialog.vue'
import type { ImportPreview } from '../src/api/types'

const NASTY = '<script>alert(1)</script><b>太字</b>'
const categories = [{ id: 1, name: '食費' }, { id: 3, name: NASTY }]

function budgetDialog(over: Record<string, unknown> = {}) {
  const draft = reactive({ total: '15000', categories: { 1: '', 3: '1000' } as Record<number, string> })
  const w = mount(BudgetDialog, {
    props: { open: true, status: 'ready', loadError: '', draft, categories, saving: false, fieldErrors: {}, formError: '', ...over },
  })
  return { w, draft }
}

describe('BudgetDialog', () => {
  it('すべてテキスト入力。空欄で削除される旨を表示する', () => {
    const { w } = budgetDialog()
    const inputs = w.findAll('input')
    expect(inputs).toHaveLength(3)
    expect(inputs.every((i) => i.attributes('type') === 'text')).toBe(true)
    expect(w.text()).toContain('空欄にして保存すると、その予算は削除されます')
    expect((w.get('input[name="total"]').element as HTMLInputElement).value).toBe('15000')
  })
  it('入力は draft に入る(空欄も)', async () => {
    const { w, draft } = budgetDialog()
    await w.get('input[name="category-3"]').setValue('')
    await w.get('input[name="total"]').setValue('２０，０００')
    expect(draft).toEqual({ total: '２０，０００', categories: { 1: '', 3: '' } })
  })
  it('Enter(フォームの送信)で保存', async () => {
    const { w } = budgetDialog()
    await w.get('form').trigger('submit')
    expect(w.emitted('submit')).toHaveLength(1)
  })
  it('422 の項目別エラーを、該当の入力欄の近くに表示する', () => {
    const { w } = budgetDialog({
      fieldErrors: { total: '金額は1円以上で入力してください', 'categories.3': 'マイナスの金額は入力できません' },
      formError: '入力内容を確認してください',
    })
    expect(w.get('[data-field="total"] .field-error').text()).toBe('金額は1円以上で入力してください')
    expect(w.get('[data-field="categories.3"] .field-error').text()).toBe('マイナスの金額は入力できません')
    expect(w.get('[data-field="categories.1"]').find('.field-error').exists()).toBe(false)
    const input = w.get('input[name="total"]')
    expect(input.attributes('aria-invalid')).toBe('true')
    expect(w.get(`#${input.attributes('aria-describedby')}`).text()).toBe('金額は1円以上で入力してください')
  })
  it('保存中はボタンを無効にし、送信しない', async () => {
    const { w } = budgetDialog({ saving: true })
    expect(w.get('[data-test="save-budget"]').attributes('disabled')).toBeDefined()
    await w.get('form').trigger('submit')
    expect(w.emitted('submit')).toBeUndefined()
  })
  it('カテゴリ名・エラーメッセージは文字のまま', () => {
    const { w } = budgetDialog({ fieldErrors: { 'categories.3': NASTY }, formError: NASTY })
    expect(w.get('[data-field="categories.3"] label').text()).toBe(NASTY)
    expect(w.get('[data-field="categories.3"] .field-error').text()).toBe(NASTY)
    expect(w.get('[role="alert"]').text()).toContain(NASTY)
    expect(w.find('dialog b').exists()).toBe(false)
    expect(w.find('dialog script').exists()).toBe(false)
  })
  it('読み込み中・読み込みエラー', async () => {
    expect(budgetDialog({ status: 'loading' }).w.find('[role="status"]').exists()).toBe(true)
    const { w } = budgetDialog({ status: 'error', loadError: '読み込めません' })
    expect(w.get('[role="alert"]').text()).toContain('読み込めません')
    expect(w.find('input').exists()).toBe(false)
    expect(w.get('[data-test="save-budget"]').attributes('disabled')).toBeDefined()
  })
})

describe('CsvCard(書き出し範囲)', () => {
  it('範囲は固定の ID で持ち、件数の表示が変わっても選択が外れない', async () => {
    const w = mount(CsvCard, { props: { filteredCount: 4, allCount: 11, downloading: false, error: '' } })
    const radio = (id: string) => w.get(`input[type="radio"][value="${id}"]`)
    expect((radio('filtered').element as HTMLInputElement).checked).toBe(true)
    await radio('all').setValue(true)
    await w.setProps({ filteredCount: 3, allCount: 10 })
    expect(w.text()).toContain('全件(10件)')
    expect(w.text()).toContain('表示中の明細(3件)')
    expect((radio('all').element as HTMLInputElement).checked).toBe(true)
    expect((radio('filtered').element as HTMLInputElement).checked).toBe(false)
    await w.get('[data-test="download-csv"]').trigger('click')
    expect(w.emitted('download')).toEqual([['all']])
  })
  it('ダウンロード中はボタンを無効にする', () => {
    const w = mount(CsvCard, { props: { filteredCount: 4, allCount: null, downloading: true, error: '' } })
    expect(w.get('[data-test="download-csv"]').attributes('disabled')).toBeDefined()
  })
})

const preview = (over: Partial<ImportPreview> = {}): ImportPreview => ({
  encoding: 'UTF-8', valid_count: 2, new_count: 1, duplicate_count: 1, errors: [], can_import: true,
  head: [
    { line: 2, date: '2026-12-01', amount: 1200, category_id: 3, category_name: NASTY, memo: NASTY, duplicate: false },
    { line: 3, date: '2026-12-02', amount: 300, category_id: 1, category_name: '食費', memo: '重複行', duplicate: true },
  ],
  ...over,
})
function importDialog(over: Record<string, unknown> = {}) {
  return mount(CsvImportDialog, {
    props: {
      open: true, phase: 'ready', fileName: `${NASTY}.csv`, preview: preview(), error: '', includeDuplicates: false,
      toImport: 1, canImport: true, ...over,
    },
  })
}

describe('CsvImportDialog', () => {
  it('正常: 文字コード・件数・先頭の行(新規/重複)を表示し、取り込める', () => {
    const w = importDialog()
    expect(w.text()).toContain('文字コード: UTF-8')
    expect(w.get('[data-test="count-import"]').text()).toContain('1件')
    expect(w.get('[data-test="count-duplicate"]').text()).toContain('1件')
    expect(w.get('[data-test="count-error"]').text()).toContain('0件')
    const rows = w.findAll('[data-test="preview-row"]')
    expect(rows.map((r) => r.get('.state').text())).toEqual(['新規', '重複'])
    expect(rows[0]!.get('.amount').text()).toBe('¥1,200')
    expect(w.get('[data-test="run-import"]').attributes('disabled')).toBeUndefined()
    expect(w.get('[data-test="run-import"]').text()).toContain('1件を取り込む')
  })
  it('重複あり: チェックは初期状態で外れていて、切り替えを通知する', async () => {
    const w = importDialog()
    const box = w.get('input[data-test="include-duplicates"]')
    expect((box.element as HTMLInputElement).checked).toBe(false)
    await box.setValue(true)
    expect(w.emitted('update:includeDuplicates')).toEqual([[true]])
  })
  it('重複がなければ、チェックは押せない', () => {
    const w = importDialog({ preview: preview({ duplicate_count: 0 }) })
    expect(w.get('input[data-test="include-duplicates"]').attributes('disabled')).toBeDefined()
  })
  it('エラーあり: 行番号と理由を表示し、取り込みボタンは無効', () => {
    const w = importDialog({
      preview: preview({ can_import: false, errors: [{ line: 4, reasons: ['存在しないカテゴリです: 謎', NASTY] }] }),
      canImport: false,
    })
    const row = w.get('[data-test="error-row"]')
    expect(row.text()).toContain('4')
    expect(row.text()).toContain('存在しないカテゴリです: 謎')
    expect(row.text()).toContain(NASTY)
    expect(w.text()).toContain('エラーの行があるため取り込めません')
    expect(w.get('[data-test="run-import"]').attributes('disabled')).toBeDefined()
  })
  it('ファイル名・カテゴリ名・メモ・エラーメッセージは文字のまま', () => {
    const w = importDialog({ error: NASTY })
    expect(w.text()).toContain(`${NASTY}.csv`)
    expect(w.findAll('[data-test="preview-row"]')[0]!.get('.memo').text()).toBe(NASTY)
    expect(w.get('[role="alert"]').text()).toContain(NASTY)
    expect(w.find('dialog b').exists()).toBe(false)
    expect(w.find('dialog script').exists()).toBe(false)
  })
  it('確認中・取り込み中はボタンを無効にする', () => {
    expect(importDialog({ phase: 'previewing', preview: null }).find('[role="status"]').exists()).toBe(true)
    const w = importDialog({ phase: 'importing' })
    expect(w.get('[data-test="run-import"]').attributes('disabled')).toBeDefined()
    expect(w.get('[data-test="run-import"]').text()).toContain('取り込み中')
    expect(w.get('input[type="file"]').attributes('disabled')).toBeDefined()
  })
  it('ファイルを選ぶと select を通知する', async () => {
    const w = importDialog({ phase: 'idle', preview: null, fileName: '' })
    const input = w.get('input[type="file"]')
    const file = new File(['x'], 'a.csv')
    Object.defineProperty(input.element, 'files', { value: [file] })
    await input.trigger('change')
    expect(w.emitted('select')).toEqual([[file]])
  })
})
