"""明細表の選択状態の整理(純粋関数)。

選択は支出 ID の集合で持つ。st.dataframe 自身は選択を「行の位置」で保存するため、
- 表示されていない ID は選択から外す(prune)
- 表の key を「表示中の ID の並び」と「世代(リセット用のカウンタ)」から作る(table_key)。
  削除や一括操作のあとは世代を進めて(reset)、表の位置ベースの状態を必ず捨てる
"""

import hashlib
from collections.abc import Iterable, Sequence


def prune(selected: set[int], visible_ids: Iterable[int]) -> set[int]:
    """表示中の行の ID だけを残す(削除済み・絞り込みや月切替で非表示の ID を外す)。"""
    return selected & set(visible_ids)


def ids_from_rows(visible_ids: Sequence[int], rows: Iterable[int]) -> set[int]:
    """表が返した選択行の位置を、支出 ID に直す。範囲外の位置は無視する。"""
    return {visible_ids[i] for i in rows if 0 <= i < len(visible_ids)}


def default_rows(selected: set[int], visible_ids: Sequence[int]) -> list[int]:
    """選択中の ID が表のどの位置にあるか(表を作り直すときに復元する選択)。"""
    return [i for i, eid in enumerate(visible_ids) if eid in selected]


def table_key(visible_ids: Sequence[int], generation: int) -> str:
    """表のウィジェットの key。表示行か世代が変われば別の key になり、状態がリセットされる。"""
    digest = hashlib.sha1(",".join(map(str, visible_ids)).encode()).hexdigest()[:16]
    return f"table_{generation}_{digest}"


def reset(generation: int) -> tuple[set[int], int]:
    """削除・一括操作のあと: 選択を空にし、世代を1つ進める。"""
    return set(), generation + 1
