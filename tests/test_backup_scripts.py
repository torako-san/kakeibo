"""scripts/backup.sh と scripts/prune_backups.sh のテスト。

一時ディレクトリ(tmp_path)だけを使う。HOME も一時ディレクトリにし、本物の ~/dev/backup・data/ や
Docker には触れない(Docker の分岐は、PATH の先頭に置いた偽の docker コマンドで確かめる)。
"""
import hashlib
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from datetime import date
from pathlib import Path

import pytest

from kakeibo import db

ROOT = Path(__file__).resolve().parents[1]
BACKUP = ROOT / "scripts" / "backup.sh"
PRUNE = ROOT / "scripts" / "prune_backups.sh"
NAME = re.compile(r"^kakeibo-\d{8}-\d{6}-(?P<label>.+)\.db$")

pytestmark = pytest.mark.skipif(shutil.which("sqlite3") is None, reason="sqlite3 コマンドがない")

FAKE_DOCKER = """#!/bin/bash
# テスト用の偽の docker。呼ばれた引数を記録し、exec では「コンテナの中」の代わりにホストの Python を動かす
echo "$*" >> "$FAKE_DOCKER_LOG"
case " $* " in
  *" ps "*) printf '%s\\n' $FAKE_RUNNING; exit 0 ;;
  *" exec "*)
    while [ $# -gt 0 ]; do
      if [ "$1" = "-c" ]; then shift; KAKEIBO_DB="$FAKE_CONTAINER_DB" exec "$FAKE_PYTHON" -c "$1"; fi
      shift
    done
    exit 1 ;;
esac
exit 1
"""


# ---- 準備 ----

def make_db(path: Path) -> Path:
    """明細3件・全体予算・カテゴリ予算2件のテスト用 DB。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = db.connect(path)
    db.init_db(conn)
    db.add_expense(conn, date(2026, 12, 1), 1200, 1, "ランチ")
    db.add_expense(conn, date(2026, 12, 2), 3400, 2, "洗剤")
    db.add_expense(conn, date(2026, 12, 3), 800, 3, "電車")
    db.set_total_budget(conn, 30000)
    db.set_category_budget(conn, 1, 5000)
    db.set_category_budget(conn, 3, 2000)
    conn.commit()
    conn.close()
    return path


def counts(path: Path) -> dict[str, int]:
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return {table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                for table in ("expenses", "category_budgets", "total_budget", "categories")}
    finally:
        conn.close()


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def env(tmp_path):
    """本物の場所を指さない環境変数(HOME も一時ディレクトリ)。"""
    home = tmp_path / "home"
    home.mkdir()
    return {
        "PATH": os.environ["PATH"],
        "HOME": str(home),
        "LANG": "ja_JP.UTF-8",
        "KAKEIBO_DATA_DIR": str(tmp_path / "data"),
        "KAKEIBO_BACKUP_DIR": str(tmp_path / "backup"),
        "KAKEIBO_BACKUP_MODE": "file",
    }


@pytest.fixture
def source(tmp_path):
    return make_db(tmp_path / "data" / "kakeibo.db")


def run(script: Path, *args: str, env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(script), *args], env=env, capture_output=True, text=True,
                          timeout=60)


def backups(directory: Path) -> list[Path]:
    return sorted(p for p in directory.iterdir() if NAME.match(p.name)) if directory.exists() else []


# ---- backup.sh ----

def test_backup_creates_consistent_copy(env, source, tmp_path):
    before = digest(source)
    res = run(BACKUP, env=env)
    assert res.returncode == 0, res.stderr
    files = backups(tmp_path / "backup")
    assert len(files) == 1
    assert NAME.match(files[0].name)["label"] == "auto"
    assert counts(files[0]) == counts(source) == {
        "expenses": 3, "category_budgets": 2, "total_budget": 1, "categories": 10}
    assert digest(source) == before  # 元の DB は変えない
    # 整合性の確認と件数を表示する
    assert "integrity_check: ok" in res.stdout
    assert "明細: 3件" in res.stdout
    assert "全体予算: 1件" in res.stdout and "カテゴリ予算: 2件" in res.stdout
    assert str(files[0]) in res.stdout
    # 作業用の一時ファイルを残さない
    assert [p.name for p in (tmp_path / "backup").iterdir()] == [files[0].name]


def test_backup_with_label(env, source, tmp_path):
    res = run(BACKUP, "before-upgrade", env=env)
    assert res.returncode == 0, res.stderr
    [file] = backups(tmp_path / "backup")
    assert NAME.match(file.name)["label"] == "before-upgrade"


@pytest.mark.parametrize("label", ["../x", "a/b", "", "-x", "a b", "日本語", ".hidden", "x;rm"])
def test_backup_rejects_bad_label(env, source, tmp_path, label):
    res = run(BACKUP, label, env=env)
    assert res.returncode != 0
    assert res.stderr.strip()
    assert backups(tmp_path / "backup") == []


def test_backup_default_dir_is_home_dev_backup(env, source, tmp_path):
    del env["KAKEIBO_BACKUP_DIR"]  # HOME は一時ディレクトリ
    res = run(BACKUP, env=env)
    assert res.returncode == 0, res.stderr
    assert len(backups(Path(env["HOME"]) / "dev" / "backup")) == 1


def keep_old(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    old = directory / "kakeibo-20260101-000000-auto.db"
    old.write_bytes(b"old backup")
    return old


def test_backup_fails_when_source_missing(env, tmp_path):
    old = keep_old(tmp_path / "backup")
    res = run(BACKUP, env=env)
    assert res.returncode != 0
    assert "kakeibo.db" in res.stderr
    assert sorted(p.name for p in (tmp_path / "backup").iterdir()) == [old.name]
    assert old.read_bytes() == b"old backup"
    assert not (tmp_path / "data" / "kakeibo.db").exists()  # 空の DB を作らない


def test_backup_fails_on_corrupt_source(env, tmp_path):
    old = keep_old(tmp_path / "backup")
    bad = tmp_path / "data" / "kakeibo.db"
    bad.parent.mkdir(parents=True)
    bad.write_bytes(b"this is not a sqlite database" * 100)
    res = run(BACKUP, env=env)
    assert res.returncode != 0 and res.stderr.strip()
    assert sorted(p.name for p in (tmp_path / "backup").iterdir()) == [old.name]
    assert old.read_bytes() == b"old backup"


def test_backup_fails_on_unknown_mode(env, source, tmp_path):
    env["KAKEIBO_BACKUP_MODE"] = "cloud"
    assert run(BACKUP, env=env).returncode != 0
    assert backups(tmp_path / "backup") == []


# ---- backup.sh: Docker 版(偽の docker で確かめる) ----

@pytest.fixture
def fake_docker(env, tmp_path, source):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    docker = bin_dir / "docker"
    docker.write_text(FAKE_DOCKER, encoding="utf-8")
    docker.chmod(0o755)
    log = tmp_path / "docker.log"
    env.update({
        "PATH": f"{bin_dir}{os.pathsep}{env['PATH']}",
        "KAKEIBO_BACKUP_MODE": "auto",
        "FAKE_DOCKER_LOG": str(log),
        "FAKE_RUNNING": "kakeibo kakeibo-web",
        "FAKE_CONTAINER_DB": str(source),
        "FAKE_PYTHON": sys.executable,
    })
    return log


def test_backup_uses_docker_when_web_is_running(env, fake_docker, source, tmp_path):
    before = digest(source)
    res = run(BACKUP, env=env)
    assert res.returncode == 0, res.stderr
    calls = fake_docker.read_text(encoding="utf-8")
    assert "compose exec -T kakeibo-web python" in calls
    [file] = backups(tmp_path / "backup")
    assert counts(file) == counts(source)
    assert digest(source) == before
    assert "Docker" in res.stdout


def test_backup_copies_file_when_web_is_stopped(env, fake_docker, source, tmp_path):
    env["FAKE_RUNNING"] = "kakeibo"  # Streamlit 版だけが動いている
    res = run(BACKUP, env=env)
    assert res.returncode == 0, res.stderr
    assert "exec" not in fake_docker.read_text(encoding="utf-8")
    assert "ファイルからコピーします" in res.stdout  # 自動で切り替えたことを表示する
    [file] = backups(tmp_path / "backup")
    assert counts(file) == counts(source)


def test_backup_docker_mode_fails_when_web_is_stopped(env, fake_docker, tmp_path):
    env["KAKEIBO_BACKUP_MODE"] = "docker"
    env["FAKE_RUNNING"] = ""
    res = run(BACKUP, env=env)
    assert res.returncode != 0 and "kakeibo-web" in res.stderr
    assert backups(tmp_path / "backup") == []


def test_backup_fails_when_docker_exec_fails(env, fake_docker, tmp_path):
    old = keep_old(tmp_path / "backup")
    env["FAKE_PYTHON"] = "false"  # コンテナの中のコマンドが失敗した
    res = run(BACKUP, env=env)
    assert res.returncode != 0 and res.stderr.strip()
    assert sorted(p.name for p in (tmp_path / "backup").iterdir()) == [old.name]


# ---- prune_backups.sh ----

MANUAL = ["kakeibo-20250101-000000-before-upgrade.db", "kakeibo-20250102-000000-manual.db",
          "kakeibo-20250103-000000-before-auto.db", "kakeibo-20250104-000000-auto-old.db",
          "kakeibo-20250105-000000-autox.db"]
OTHERS = ["notes.txt", "kakeibo-20250106-000000-auto.db.bak", "kakeibo-auto.db",
          "kakeibo-2025010-000000-auto.db", "other-20250107-000000-auto.db"]


def auto_name(i: int) -> str:
    return f"kakeibo-202601{i // 10 + 1:02d}-{i % 10:02d}0000-auto.db"


@pytest.fixture
def backup_dir(tmp_path):
    d = tmp_path / "backup"
    d.mkdir()
    for i in range(20):
        (d / auto_name(i)).write_bytes(b"auto")
    for name in MANUAL + OTHERS:
        (d / name).write_bytes(b"keep")
    return d


def names(d: Path) -> set[str]:
    return {p.name for p in d.iterdir()}


def autos(d: Path) -> list[str]:
    return sorted(n for n in names(d) if re.fullmatch(r"kakeibo-\d{8}-\d{6}-auto\.db", n))


def test_prune_default_is_dry_run(env, backup_dir):
    before = names(backup_dir)
    res = run(PRUNE, env=env)
    assert res.returncode == 0, res.stderr
    assert names(backup_dir) == before
    oldest = sorted(auto_name(i) for i in range(20))[:6]
    for name in oldest:
        assert name in res.stdout
    assert "dry-run" in res.stdout
    for name in MANUAL:
        assert name not in res.stdout


def test_prune_dry_run_option_deletes_nothing(env, backup_dir):
    before = names(backup_dir)
    res = run(PRUNE, "--dry-run", "--keep", "2", env=env)
    assert res.returncode == 0, res.stderr
    assert names(backup_dir) == before


def test_prune_apply_keeps_latest_14_and_all_manual(env, backup_dir):
    all_auto = autos(backup_dir)
    res = run(PRUNE, "--apply", env=env)
    assert res.returncode == 0, res.stderr
    assert autos(backup_dir) == all_auto[-14:]
    for name in MANUAL + OTHERS:
        assert (backup_dir / name).exists(), name


def test_prune_apply_with_keep(env, backup_dir):
    all_auto = autos(backup_dir)
    res = run(PRUNE, "--apply", "--keep", "3", env=env)
    assert res.returncode == 0, res.stderr
    assert autos(backup_dir) == all_auto[-3:]
    for name in MANUAL + OTHERS:
        assert (backup_dir / name).exists(), name


def test_prune_fewer_than_keep_deletes_nothing(env, backup_dir):
    before = names(backup_dir)
    res = run(PRUNE, "--apply", "--keep", "50", env=env)
    assert res.returncode == 0, res.stderr
    assert names(backup_dir) == before


def test_prune_never_deletes_only_manual(env, tmp_path):
    d = tmp_path / "backup"
    d.mkdir()
    for name in MANUAL:
        (d / name).write_bytes(b"keep")
    res = run(PRUNE, "--apply", "--keep", "1", env=env)
    assert res.returncode == 0, res.stderr
    assert names(d) == set(MANUAL)


def test_prune_skips_symlinks_and_directories(env, tmp_path):
    d = tmp_path / "backup"
    d.mkdir()
    target = tmp_path / "outside.db"
    target.write_bytes(b"outside")
    (d / "kakeibo-20200101-000000-auto.db").symlink_to(target)
    (d / "kakeibo-20200102-000000-auto.db").mkdir()
    (d / "kakeibo-20260101-000000-auto.db").write_bytes(b"auto")
    res = run(PRUNE, "--apply", "--keep", "1", env=env)
    assert res.returncode == 0, res.stderr
    assert target.read_bytes() == b"outside"
    assert (d / "kakeibo-20200101-000000-auto.db").is_symlink()
    assert (d / "kakeibo-20200102-000000-auto.db").is_dir()


@pytest.mark.parametrize("args", [["--keep", "0"], ["--keep", "-1"], ["--keep", "abc"], ["--keep"],
                                  ["--unknown"], ["--apply", "--dry-run"]])
def test_prune_rejects_bad_arguments(env, backup_dir, args):
    before = names(backup_dir)
    if "--apply" not in args and "--dry-run" not in args:
        args = [*args, "--apply"]  # 引数が正しければ消してしまう条件で、確かに止まることを見る
    res = run(PRUNE, *args, env=env)
    assert res.returncode != 0 and res.stderr.strip()
    assert names(backup_dir) == before


def test_prune_fails_when_dir_missing(env, tmp_path):
    res = run(PRUNE, "--apply", env=env)
    assert res.returncode != 0 and res.stderr.strip()


def test_prune_default_dir_is_home_dev_backup(env, tmp_path):
    del env["KAKEIBO_BACKUP_DIR"]
    d = Path(env["HOME"]) / "dev" / "backup"
    d.mkdir(parents=True)
    for i in range(3):
        (d / auto_name(i)).write_bytes(b"auto")
    res = run(PRUNE, "--apply", "--keep", "1", env=env)
    assert res.returncode == 0, res.stderr
    assert autos(d) == [sorted(auto_name(i) for i in range(3))[-1]]
