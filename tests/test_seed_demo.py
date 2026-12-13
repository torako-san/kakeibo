"""scripts/seed_demo.py(デモ用のダミーデータの投入)のテスト。

一時ディレクトリ(tmp_path)の DB だけを使う。本物の data/kakeibo.db は開かない
(保護の判定は、ファイルに触れない関数 is_protected で確かめる)。
"""
import hashlib
import importlib.util
import os
import sqlite3
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from kakeibo import db, db_session
from kakeibo.schemas import YearMonth
from kakeibo.services import budgets as budget_service

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "seed_demo.py"
TODAY = "2026-12-13"

# ダミーのメモとして使ってよい、一般的な言葉(実在の店名・個人名を入れないための確認)
GENERIC_MEMOS = {
    "スーパー", "コンビニ", "パン屋", "外食", "ランチ", "お弁当",
    "洗剤", "ティッシュ", "文房具",
    "電車", "バス", "タクシー",
    "家賃",
    "電気代", "ガス代", "水道代",
    "スマホ代", "インターネット",
    "映画", "本", "カフェ", "ゲーム",
    "シャツ", "靴",
    "病院", "薬",
    "美容院", "プレゼント",
}


def run(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if not k.startswith("KAKEIBO_")}
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True, text=True, env=env, cwd=cwd or ROOT, timeout=60,
    )


def load_module():
    spec = importlib.util.spec_from_file_location("seed_demo", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rows(path: Path) -> list[tuple]:
    conn = sqlite3.connect(path)
    try:
        return conn.execute(
            "SELECT e.date, e.amount, c.name, e.memo FROM expenses e"
            " JOIN categories c ON c.id = e.category_id ORDER BY e.id"
        ).fetchall()
    finally:
        conn.close()


def budget_rows(path: Path) -> tuple[list[tuple], list[tuple]]:
    conn = sqlite3.connect(path)
    try:
        total = conn.execute("SELECT amount FROM total_budget").fetchall()
        cats = conn.execute("SELECT category_id, amount FROM category_budgets").fetchall()
        return total, cats
    finally:
        conn.close()


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def seeded(tmp_path: Path, today: str = TODAY) -> Path:
    path = tmp_path / "demo.db"
    result = run(str(path), "--today", today)
    assert result.returncode == 0, result.stderr
    return path


# ---- 投入する内容 ----

def test_seeds_about_40_expenses_over_3_months(tmp_path):
    data = rows(seeded(tmp_path))
    assert 35 <= len(data) <= 45
    months = {d[:7] for d, *_ in data}
    assert months == {"2026-10", "2026-11", "2026-12"}
    assert all(d <= TODAY for d, *_ in data)          # 未来の日付はない
    assert all(isinstance(a, int) and a > 0 for _, a, _, _ in data)


def test_uses_every_category(tmp_path):
    data = rows(seeded(tmp_path))
    assert {name for _, _, name, _ in data} == set(db.DEFAULT_CATEGORIES)


def test_memos_are_generic_words_only(tmp_path):
    memos = {memo for *_, memo in rows(seeded(tmp_path))}
    assert memos <= GENERIC_MEMOS, memos - GENERIC_MEMOS


def test_sets_total_and_category_budgets(tmp_path):
    total, cats = budget_rows(seeded(tmp_path))
    assert len(total) == 1 and total[0][0] > 0
    assert len(cats) >= 3


def test_budget_states_include_ok_warning_and_over_this_month(tmp_path):
    """スクリーンショットで、予算の3つの状態(余裕・注意・超過)が見えるようにする。"""
    path = seeded(tmp_path)
    with db_session.session(path) as conn:
        overview = budget_service.budget_overview(conn, YearMonth(2026, 12))
    levels = {c.status.level.value for c in overview.categories}
    assert {"ok", "warning", "over"} <= levels
    assert overview.total is not None and overview.total.level.value == "ok"


def test_same_day_gives_same_data(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    a = seeded(tmp_path / "a")
    b = seeded(tmp_path / "b")
    assert rows(a) == rows(b)


def test_dates_follow_today(tmp_path):
    data = rows(seeded(tmp_path, today="2026-03-01"))
    assert {d[:7] for d, *_ in data} == {"2026-01", "2026-02", "2026-03"}
    assert all(d <= "2026-03-01" for d, *_ in data)


def test_prints_counts(tmp_path):
    path = tmp_path / "demo.db"
    result = run(str(path), "--today", TODAY)
    assert result.returncode == 0
    n = len(rows(path))
    assert f"明細: {n}件" in result.stdout
    assert str(path) in result.stdout


# ---- 空の DB だけに書き込む ----

def test_accepts_empty_file(tmp_path):
    path = tmp_path / "demo.db"
    path.write_bytes(b"")
    assert run(str(path), "--today", TODAY).returncode == 0
    assert len(rows(path)) > 0


def test_accepts_initialized_empty_db(tmp_path):
    path = tmp_path / "demo.db"
    db_session.initialize(path)
    assert run(str(path), "--today", TODAY).returncode == 0
    assert len(rows(path)) > 0


def _db_with(tmp_path: Path, sql: str) -> Path:
    path = tmp_path / "demo.db"
    db_session.initialize(path)
    conn = sqlite3.connect(path)
    with conn:
        conn.execute(sql)
    conn.close()
    return path


@pytest.mark.parametrize("sql", [
    "INSERT INTO expenses (date, amount, category_id, memo) VALUES ('2026-01-01', 100, 1, 'x')",
    "INSERT INTO total_budget (id, amount) VALUES (1, 1000)",
    "INSERT INTO category_budgets (category_id, amount) VALUES (1, 1000)",
])
def test_refuses_db_with_data_without_writing(tmp_path, sql):
    path = _db_with(tmp_path, sql)
    before = digest(path)
    result = run(str(path), "--today", TODAY)
    assert result.returncode != 0
    assert "データが入っている" in result.stderr
    assert digest(path) == before
    assert not list(tmp_path.glob("demo.db-*"))   # ジャーナルなども作らない


def test_second_run_is_refused(tmp_path):
    path = seeded(tmp_path)
    before = digest(path)
    result = run(str(path), "--today", TODAY)
    assert result.returncode != 0
    assert digest(path) == before


def test_refuses_non_sqlite_file(tmp_path):
    path = tmp_path / "notes.db"
    path.write_text("これは SQLite ではない\n", encoding="utf-8")
    before = digest(path)
    result = run(str(path), "--today", TODAY)
    assert result.returncode != 0
    assert digest(path) == before


def test_refuses_missing_folder(tmp_path):
    path = tmp_path / "nothing" / "demo.db"
    result = run(str(path), "--today", TODAY)
    assert result.returncode != 0
    assert not path.parent.exists()


def test_refuses_directory(tmp_path):
    result = run(str(tmp_path), "--today", TODAY)
    assert result.returncode != 0
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("args", [[], ["--today", TODAY], ["a.db", "b.db"]])
def test_requires_exactly_one_path(tmp_path, args):
    result = run(*args, cwd=tmp_path)
    assert result.returncode == 2
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("today", ["2026-13-01", "20261213", "tomorrow"])
def test_rejects_bad_today(tmp_path, today):
    path = tmp_path / "demo.db"
    result = run(str(path), "--today", today)
    assert result.returncode != 0
    assert not path.exists()


# ---- 本物の DB を守る(ファイルには触れずに判定だけを確かめる)----

def test_real_db_path_is_protected():
    seed = load_module()
    assert seed.is_protected(ROOT / "data" / "kakeibo.db")
    assert seed.is_protected(ROOT / "data" / "other.db")          # data/ の下はすべて
    assert seed.is_protected(ROOT / "data" / ".." / "data" / "kakeibo.db")
    assert seed.is_protected(Path.home() / "dev" / "backup" / "kakeibo-20260101-000000-auto.db")


def test_symlink_into_protected_folder_is_protected(tmp_path):
    seed = load_module()
    link = tmp_path / "link"
    link.symlink_to(ROOT / "data", target_is_directory=True)   # リンクを作るだけ(data/ の中は開かない)
    assert seed.is_protected(link / "kakeibo.db")


def test_relative_real_db_path_is_protected(monkeypatch):
    seed = load_module()
    monkeypatch.chdir(ROOT)
    assert seed.is_protected(Path("data/kakeibo.db"))


def test_temp_path_is_not_protected(tmp_path):
    seed = load_module()
    assert not seed.is_protected(tmp_path / "demo.db")


def test_protected_path_is_refused_before_opening(tmp_path, monkeypatch):
    """保護したパスでは、ファイルを開く前に止まる(開く関数が呼ばれない)。"""
    seed = load_module()
    target = tmp_path / "demo.db"
    monkeypatch.setattr(seed, "is_protected", lambda p: True)
    opened = []
    monkeypatch.setattr(seed, "check_empty", lambda p: opened.append(p))
    monkeypatch.setattr(seed, "seed", lambda *a, **k: opened.append(a))
    assert seed.main([str(target), "--today", TODAY]) != 0
    assert opened == []
    assert not target.exists()
