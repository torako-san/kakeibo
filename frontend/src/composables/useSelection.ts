// 明細の選択状態(ID の Set)。表示中の行が変わったら、見えなくなった行を選択から外す
import { type Ref, computed, shallowRef, watch } from 'vue'
import type { Expense } from '../api/types'
import { type Selection, editTarget, headerState, prune, selectAll, selectedRows, toggle } from '../lib/selection'

export function useSelection(rows: Ref<readonly Expense[]>) {
  const selected = shallowRef<Selection>(new Set())
  const visibleIds = computed(() => rows.value.map((r) => r.id))

  watch(visibleIds, (ids) => { selected.value = prune(selected.value, ids) })

  return {
    selected,
    /** 表示中かつ選択中の行(削除の対象)。 */
    targets: computed(() => selectedRows(selected.value, rows.value)),
    /** ちょうど1件を選択しているときの、その行(編集の対象)。 */
    editTarget: computed(() => editTarget(selected.value, rows.value)),
    header: computed(() => headerState(selected.value, visibleIds.value)),
    toggle(id: number, on: boolean) {
      if (on && !visibleIds.value.includes(id)) return
      selected.value = toggle(selected.value, id, on)
    },
    selectAll() { selected.value = selectAll(visibleIds.value) },
    clear() { selected.value = new Set() },
  }
}
