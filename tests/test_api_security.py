"""API のセキュリティ(Host・CORS・カスタムヘッダー・Origin・サイズ上限)と、層の決まりのテスト。"""
import ast
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api_helpers import BASE_URL, FOOD, WRITE, seed, stored
from kakeibo import config, db_session
from kakeibo.api.main import create_app

PACKAGE_DIR = Path(__file__).resolve().parents[1] / "src" / "kakeibo"
API_DIR = PACKAGE_DIR / "api"
NEW_EXPENSE = {"date": "2026-12-03", "amount": 100, "category_id": FOOD}


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "api.db"
    monkeypatch.setenv("KAKEIBO_DB", str(path))
    return path


@pytest.fixture
def ids(db_path):
    return seed(db_path)


def make_client(base_url=BASE_URL):
    return TestClient(create_app(), base_url=base_url, raise_server_exceptions=False)


@pytest.fixture
def client(db_path):
    with make_client() as c:
        yield c


# ---- Host ヘッダー(DNS リバインディング対策) ----

@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "localhost:8000", "127.0.0.1:8000"])
def test_allowed_hosts(client, host):
    assert client.get("/api/health", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("host", ["evil.example", "192.168.0.12:8000", "localhost.evil.example",
                                  "0.0.0.0:8000"])
def test_rejected_hosts(client, host):
    assert client.get("/api/health", headers={"Host": host}).status_code == 400


def test_rejected_host_cannot_write(ids, db_path):
    with make_client("http://evil.example") as c:
        assert c.post("/api/expenses", headers=WRITE, json=NEW_EXPENSE).status_code == 400
    assert len(stored(db_path)) == 4


# ---- CORS ----

def preflight(client, origin, method="POST"):
    return client.options("/api/expenses", headers={
        "Origin": origin, "Access-Control-Request-Method": method,
        "Access-Control-Request-Headers": "content-type,x-kakeibo-client"})


@pytest.mark.parametrize("origin", ["http://localhost:5173", "http://127.0.0.1:5173"])
def test_cors_allowed_origins(client, origin):
    res = preflight(client, origin)
    assert res.status_code == 200
    assert res.headers["access-control-allow-origin"] == origin
    assert "x-kakeibo-client" in res.headers["access-control-allow-headers"].lower()
    assert "access-control-allow-credentials" not in res.headers
    res = client.get("/api/health", headers={"Origin": origin})
    assert res.headers["access-control-allow-origin"] == origin


@pytest.mark.parametrize("origin", ["http://evil.example", "http://localhost:3000", "null",
                                    "https://localhost:5173"])
def test_cors_rejected_origins(client, origin):
    res = preflight(client, origin)
    assert res.headers.get("access-control-allow-origin") is None
    res = client.get("/api/health", headers={"Origin": origin})
    assert res.headers.get("access-control-allow-origin") is None


def test_cors_origins_from_env(db_path, monkeypatch):
    monkeypatch.setenv("KAKEIBO_CORS_ORIGINS", " http://localhost:3000 ,http://127.0.0.1:3000")
    assert config.cors_origins() == ["http://localhost:3000", "http://127.0.0.1:3000"]
    with make_client() as c:
        assert preflight(c, "http://localhost:3000").headers["access-control-allow-origin"] == (
            "http://localhost:3000")
        assert preflight(c, "http://localhost:5173").headers.get("access-control-allow-origin") is None


@pytest.mark.parametrize("value", ["*", "http://localhost:5173,*", "localhost:5173",
                                   "http://localhost:5173/path"])
def test_cors_origins_rejects_wildcard_and_invalid(monkeypatch, value):
    monkeypatch.setenv("KAKEIBO_CORS_ORIGINS", value)
    with pytest.raises(ValueError):
        config.cors_origins()


def test_cors_origins_default():
    assert config.cors_origins() == ["http://localhost:5173", "http://127.0.0.1:5173"]


# ---- 書き込み系のカスタムヘッダー ----

@pytest.mark.parametrize("method, path, kwargs", [
    ("post", "/api/expenses", {"json": NEW_EXPENSE}),
    ("put", "/api/expenses/1", {"json": NEW_EXPENSE}),
    ("delete", "/api/expenses/1", {}),
    ("post", "/api/expenses/bulk-delete", {"json": {"ids": [1]}}),
    ("put", "/api/budgets", {"json": {"total": 100}}),
    ("post", "/api/csv/preview", {"files": {"file": ("a.csv", b"x")}}),
    ("post", "/api/csv/import", {"files": {"file": ("a.csv", b"x")}}),
])
@pytest.mark.parametrize("headers", [{}, {"X-Kakeibo-Client": "other"}, {"X-Kakeibo-Client": ""}])
def test_write_requires_client_header(client, ids, db_path, method, path, kwargs, headers):
    res = getattr(client, method)(path, headers=headers, **kwargs)
    assert res.status_code == 403
    assert res.json() == {"message": "この操作は許可されていません"}
    assert len(stored(db_path)) == 4
    assert client.get("/api/budgets").json()["total"] is None


def test_read_does_not_require_client_header(client, ids):
    assert client.get("/api/expenses").status_code == 200


def test_form_post_from_other_site_is_rejected(client, ids, db_path):
    """他のサイトのフォーム(独自ヘッダーを付けられない)からの送信は 403。"""
    res = client.post("/api/expenses/bulk-delete", headers={"Origin": "http://evil.example"},
                      data={"ids": "1"})
    assert res.status_code == 403 and len(stored(db_path)) == 4


# ---- 書き込み系の Origin ----

@pytest.mark.parametrize("origin", ["http://evil.example", "null", "http://localhost:3000",
                                    "http://127.0.0.1:5173.evil.example"])
def test_write_with_disallowed_origin(client, ids, db_path, origin):
    res = client.post("/api/expenses", headers={**WRITE, "Origin": origin}, json=NEW_EXPENSE)
    assert res.status_code == 403 and len(stored(db_path)) == 4


@pytest.mark.parametrize("origin", ["http://localhost:5173", "http://127.0.0.1:5173",
                                    "http://127.0.0.1"])  # 最後は API 自身(同じ Host。/docs から)
def test_write_with_allowed_origin(client, ids, origin):
    res = client.post("/api/expenses", headers={**WRITE, "Origin": origin}, json=NEW_EXPENSE)
    assert res.status_code == 201
    assert res.headers.get("access-control-allow-origin") in (origin, None)


def test_write_without_origin_is_allowed(client):
    assert client.post("/api/expenses", headers=WRITE, json=NEW_EXPENSE).status_code == 201


# ---- サイズの上限 ----

def test_request_body_over_limit_is_413(client, ids, db_path):
    body = b'{"ids": [' + b"1," * (3 * 1024 * 1024) + b"1]}"
    res = client.post("/api/expenses/bulk-delete",
                      headers={**WRITE, "Content-Type": "application/json"}, content=body)
    assert res.status_code == 413 and "message" in res.json()
    assert len(stored(db_path)) == 4


def test_request_body_over_limit_without_content_length(client, ids):
    def chunks():
        for _ in range(7):
            yield b"x" * (1024 * 1024)
    res = client.post("/api/csv/preview",
                      headers={**WRITE, "Content-Type": "multipart/form-data; boundary=b"},
                      content=chunks())
    assert res.status_code == 413


# ---- 500 で内部の情報を返さない ----

def test_docs_and_openapi_available(client):
    assert client.get("/docs").status_code == 200
    spec = client.get("/openapi.json").json()
    assert "/api/expenses" in spec["paths"] and "/api/csv/import" in spec["paths"]


def test_server_runs_without_debug():
    assert create_app().debug is False


# ---- DB 接続 ----

def test_session_sets_busy_timeout(tmp_path):
    with db_session.session(tmp_path / "x.db") as conn:
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == config.BUSY_TIMEOUT_MS
    assert config.BUSY_TIMEOUT_MS >= 1000


# ---- 層の決まり ----

def imported_names(path: Path) -> set[str]:
    """import しているモジュール名(相対 import は絶対名にする)。"""
    package = ".".join(path.relative_to(PACKAGE_DIR.parent).with_suffix("").parts[:-1])
    names = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parent = package.split(".")[: len(package.split(".")) - node.level + 1]
                base = ".".join(parent + ([node.module] if node.module else []))
            names.add(base)
            names.update(f"{base}.{a.name}" for a in node.names)
    return names


def test_api_uses_only_services():
    """API は db.py・db_ext.py・Streamlit を直接 import しない(services/ を通す)。"""
    forbidden = {"kakeibo.db", "kakeibo.db_ext", "streamlit"}
    offenders = {}
    for path in sorted(API_DIR.rglob("*.py")):
        bad = {n for n in imported_names(path) if n in forbidden or n.split(".")[0] == "streamlit"}
        if bad:
            offenders[path.name] = sorted(bad)
    assert offenders == {}
    assert len(list(API_DIR.rglob("*.py"))) >= 5


def test_services_do_not_use_web_frameworks():
    """services/ とその下の層は、FastAPI・pydantic・Starlette を import しない。"""
    offenders = {}
    for path in sorted(PACKAGE_DIR.rglob("*.py")):
        if API_DIR in path.parents or (PACKAGE_DIR / "ui") in path.parents:
            continue
        bad = {n for n in imported_names(path)
               if n.split(".")[0] in {"fastapi", "pydantic", "starlette", "uvicorn"}}
        if bad:
            offenders[path.relative_to(PACKAGE_DIR).as_posix()] = sorted(bad)
    assert offenders == {}


def test_importing_api_does_not_load_streamlit():
    code = ("import sys, kakeibo.api.main\n"
            "print(sorted(n for n in sys.modules if n.split('.')[0] == 'streamlit'))\n")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                         env={"PYTHONPATH": str(PACKAGE_DIR.parent)})
    assert out.stdout.strip() == "[]"
