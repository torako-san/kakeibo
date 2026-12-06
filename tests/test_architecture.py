"""構成のルール: src/kakeibo/ のうち ui/ 以外は Streamlit に依存しない。

将来 FastAPI などから同じサービス層を使えるようにするため。
"""
import ast
import subprocess
import sys
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parents[1] / "src" / "kakeibo"
UI_DIR = PACKAGE_DIR / "ui"


def non_ui_modules() -> list[Path]:
    return sorted(p for p in PACKAGE_DIR.rglob("*.py") if UI_DIR not in p.parents)


def imported_modules(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    return names


def test_non_ui_modules_exist():
    names = {p.relative_to(PACKAGE_DIR).as_posix() for p in non_ui_modules()}
    assert {"db.py", "config.py", "errors.py", "schemas.py", "db_session.py"} <= names
    assert any(n.startswith("services/") for n in names)


def test_no_streamlit_import_outside_ui():
    offenders = {
        p.relative_to(PACKAGE_DIR).as_posix(): sorted(m for m in imported_modules(p)
                                                      if m.split(".")[0] == "streamlit")
        for p in non_ui_modules()
    }
    assert {k: v for k, v in offenders.items() if v} == {}


def test_importing_services_does_not_load_streamlit():
    """間接的な import も含めて、サービス層を読み込んでも streamlit が読み込まれない。"""
    code = (
        "import sys, pkgutil, importlib, kakeibo, kakeibo.services as s\n"
        "for m in ('config', 'errors', 'schemas', 'db_session', 'db', 'analytics', 'budget',"
        " 'money', 'period', 'csv_io', 'forms', 'selection'):\n"
        "    importlib.import_module('kakeibo.' + m)\n"
        "for info in pkgutil.iter_modules(s.__path__):\n"
        "    importlib.import_module('kakeibo.services.' + info.name)\n"
        "print(sorted(n for n in sys.modules if n.split('.')[0] == 'streamlit'))\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True,
        env={"PYTHONPATH": str(PACKAGE_DIR.parent)},
    )
    assert out.stdout.strip() == "[]"


APP_PATH = PACKAGE_DIR.parents[1] / "app.py"
# 画面(app.py・ui/)が直接使ってはいけないモジュール。DB・検証・CSV の処理はサービス層を通す
FORBIDDEN_IN_UI = {"sqlite3", "kakeibo.db", "kakeibo.db_ext", "kakeibo.csv_io", "kakeibo.money",
                   "kakeibo.forms"}


def ui_imports(path: Path) -> set[str]:
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def test_ui_does_not_use_db_or_logic_modules_directly():
    files = [APP_PATH, *sorted(UI_DIR.rglob("*.py"))]
    offenders = {
        p.name: sorted(ui_imports(p) & FORBIDDEN_IN_UI) for p in files
    }
    assert {k: v for k, v in offenders.items() if v} == {}
