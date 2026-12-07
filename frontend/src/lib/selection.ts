// 明細の選択状態(純粋な関数)。
// 選択は行番号ではなく、支出の ID の Set で持つ(並び替え・絞り込み・削除で行番号がずれても、別の行を選ばない)
export type Selection = ReadonlySet<number>
type HasId = { readonly id: number }

export function toggle(selection: Selection, id: number, on: boolean): Selection {
  const next = new Set(selection)
  if (on) next.add(id)
  else next.delete(id)
  return next
}

/** 一括選択: 表示中の行すべて(見えない行は選ばない)。 */
export function selectAll(visibleIds: readonly number[]): Selection {
  return new Set(visibleIds)
}

/** 表示されていない ID を外す。変化がなければ同じ Set を返す。 */
export function prune(selection: Selection, visibleIds: readonly number[]): Selection {
  const visible = new Set(visibleIds)
  for (const id of selection) {
    if (!visible.has(id)) return new Set([...selection].filter((x) => visible.has(x)))
  }
  return selection
}

/** 表示中かつ選択中の行(表示順)。削除の対象はこれだけ。 */
export function selectedRows<T extends HasId>(selection: Selection, rows: readonly T[]): T[] {
  return rows.filter((r) => selection.has(r.id))
}

/** 編集の対象: 表示中の行で、ちょうど1件を選択しているときだけ。 */
export function editTarget<T extends HasId>(selection: Selection, rows: readonly T[]): T | null {
  const picked = selectedRows(selection, rows)
  return picked.length === 1 ? picked[0]! : null
}

/** 見出しのチェックボックスの状態。 */
export function headerState(selection: Selection, visibleIds: readonly number[]): 'none' | 'some' | 'all' {
  const count = visibleIds.filter((id) => selection.has(id)).length
  if (count === 0) return 'none'
  return count === visibleIds.length ? 'all' : 'some'
}
