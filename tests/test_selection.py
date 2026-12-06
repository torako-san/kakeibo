from kakeibo import selection


def test_prune_keeps_only_visible():
    assert selection.prune({1, 2, 3}, [3, 4, 1]) == {1, 3}
    assert selection.prune(set(), [1]) == set()
    assert selection.prune({1}, []) == set()


def test_ids_from_rows_maps_positions_to_ids():
    assert selection.ids_from_rows([10, 9, 6], [0, 2]) == {10, 6}
    assert selection.ids_from_rows([10, 9, 6], [5, -1, 1]) == {9}  # 範囲外は無視


def test_default_rows_are_positions_of_selected_ids():
    assert selection.default_rows({6, 10}, [10, 9, 6]) == [0, 2]
    assert selection.default_rows({99}, [10, 9, 6]) == []


def test_table_key_depends_on_visible_ids_and_generation():
    base = selection.table_key([3, 2, 1], 0)
    assert base == selection.table_key([3, 2, 1], 0)
    assert base != selection.table_key([3, 1], 0)       # 表示行が変われば別の key
    assert base != selection.table_key([3, 2, 1], 1)    # 表示行が同じでも世代が進めば別の key
    assert selection.table_key([], 0) != selection.table_key([], 1)


def test_reset_clears_ids_and_advances_generation():
    assert selection.reset(4) == (set(), 5)
