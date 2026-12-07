import { describe, expect, it } from 'vitest'
import { editTarget, headerState, prune, selectAll, selectedRows, toggle } from '../src/lib/selection'

const rows = [{ id: 11 }, { id: 7 }, { id: 30 }, { id: 2 }]
const ids = rows.map((r) => r.id)

describe('選択は支出の ID(Set)で持つ', () => {
  it('toggle は ID を足し引きし、元の Set を変えない', () => {
    const a = new Set<number>()
    const b = toggle(a, 7, true)
    expect([...b]).toEqual([7])
    expect(a.size).toBe(0)
    expect([...toggle(b, 7, false)]).toEqual([])
    expect([...toggle(b, 7, true)]).toEqual([7])
  })
  it('並び順(行番号)が変わっても、同じ ID の行が選ばれたまま', () => {
    const sel = toggle(new Set(), 30, true)
    const reordered = [{ id: 30 }, { id: 2 }, { id: 11 }]
    expect(selectedRows(sel, reordered)).toEqual([{ id: 30 }])
  })
})

describe('一括選択・選択解除・見出しの状態', () => {
  it('selectAll は表示中の行すべて', () => {
    expect([...selectAll(ids)].sort((a, b) => a - b)).toEqual([2, 7, 11, 30])
  })
  it('headerState', () => {
    expect(headerState(new Set(), ids)).toBe('none')
    expect(headerState(new Set([7]), ids)).toBe('some')
    expect(headerState(new Set(ids), ids)).toBe('all')
    expect(headerState(new Set(), [])).toBe('none')
    expect(headerState(new Set([99]), ids)).toBe('none') // 見えない ID は数えない
  })
})

describe('見えない行は選択から外す', () => {
  it('prune は表示中の ID だけを残す', () => {
    expect([...prune(new Set([11, 7, 99]), ids)]).toEqual([11, 7])
  })
  it('変化がなければ同じ Set を返す(無駄な再描画をしない)', () => {
    const sel = new Set([11, 7])
    expect(prune(sel, ids)).toBe(sel)
  })
  it('表示が0件なら空', () => {
    expect(prune(new Set([1, 2]), []).size).toBe(0)
  })
})

describe('削除・編集の対象', () => {
  it('削除の対象は「表示中かつ選択中」だけ(表示順)', () => {
    const sel = new Set([2, 11, 99])
    expect(selectedRows(sel, rows)).toEqual([{ id: 11 }, { id: 2 }])
  })
  it('連続した複数行・離れた複数行・全行', () => {
    expect(selectedRows(new Set([11, 7, 30]), rows).map((r) => r.id)).toEqual([11, 7, 30])
    expect(selectedRows(new Set([11, 2]), rows).map((r) => r.id)).toEqual([11, 2])
    expect(selectedRows(selectAll(ids), rows).map((r) => r.id)).toEqual(ids)
  })
  it('編集の対象は、ちょうど1件を選択したときだけ', () => {
    expect(editTarget(new Set([7]), rows)).toEqual({ id: 7 })
    expect(editTarget(new Set(), rows)).toBeNull()
    expect(editTarget(new Set([7, 2]), rows)).toBeNull()
    expect(editTarget(new Set([7, 99]), rows)).toEqual({ id: 7 }) // 見えない ID は対象外
    expect(editTarget(new Set([99]), rows)).toBeNull()
  })
})
