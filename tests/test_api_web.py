"""API から Vue のビルド結果(frontend/dist)を配信する機能と、配信先の Origin の許可のテスト。

KAKEIBO_WEB_DIST を指定したときだけ配信する(未指定なら、これまでどおり API だけ)。
"""
import pytest
from fastapi.testclient import TestClient

from api_helpers import BASE_URL, FOOD, WRITE, seed, stored
from kakeibo import config
from kakeibo.api.main import create_app

INDEX = "<!doctype html><html><body><div id=app></div>kakeibo-index</body></html>"
NEW_EXPENSE = {"date": "2026-12-03", "amount": 100, "category_id": FOOD}


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv(config.WEB_DIST_ENV, raising=False)
    monkeypatch.delenv(config.WEB_ORIGINS_ENV, raising=False)


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "api.db"
    monkeypatch.setenv("KAKEIBO_DB", str(path))
    return path


@pytest.fixture
def dist(tmp_path, monkeypatch):
    d = tmp_path / "dist"
    (d / "assets").mkdir(parents=True)
    (d / "index.html").write_text(INDEX, encoding="utf-8")
    (d / "assets" / "app-123.js").write_text("console.log('app')", encoding="utf-8")
    (d / "favicon.svg").write_text("<svg xmlns='http://www.w3.org/2000/svg'/>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("SECRET-OUTSIDE-DIST", encoding="utf-8")
    monkeypatch.setenv(config.WEB_DIST_ENV, str(d))
    return d


def make_client(base_url=BASE_URL):
    return TestClient(create_app(), base_url=base_url, raise_server_exceptions=False)


@pytest.fixture
def web(db_path, dist):
    with make_client() as c:
        yield c


# ---- 画面の配信 ----

@pytest.mark.parametrize("path", ["/", "/abc", "/deep/link/page", "/index.html"])
def test_serves_index_for_spa_paths(web, path):
    res = web.get(path)
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/html")
    assert "kakeibo-index" in res.text


def test_serves_static_assets(web):
    res = web.get("/assets/app-123.js")
    assert res.status_code == 200 and "console.log" in res.text
    assert "javascript" in res.headers["content-type"]
    assert web.get("/favicon.svg").status_code == 200


def test_missing_asset_is_404_not_index(web):
    """拡張子のあるファイル(JS など)が無いときは index.html を返さない(誤って HTML を JS として読ませない)。"""
    res = web.get("/assets/missing-999.js")
    assert res.status_code == 404
    assert res.json() == {"message": "見つかりません"}


def test_index_is_not_cached_and_cannot_be_framed(web):
    res = web.get("/")
    assert "no-cache" in res.headers["cache-control"]
    assert res.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in res.headers["content-security-policy"]
    assert res.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("path", ["/%2e%2e/secret.txt", "/assets/%2e%2e/%2e%2e/secret.txt",
                                  "/..%2fsecret.txt", "/assets/..%2f..%2fsecret.txt"])
def test_no_path_traversal(web, path):
    res = web.get(path)
    assert "SECRET-OUTSIDE-DIST" not in res.text


def test_symlink_out_of_dist_is_not_followed(web, dist):
    (dist / "link.txt").symlink_to(dist.parent / "secret.txt")
    res = web.get("/link.txt")
    assert res.status_code == 404 and "SECRET-OUTSIDE-DIST" not in res.text


# ---- API・ドキュメントの挙動は変わらない ----

@pytest.mark.parametrize("path", ["/api/abc", "/api", "/api/", "/api/expenses/abc/def"])
def test_unknown_api_path_is_json_404(web, path):
    res = web.get(path)
    assert res.status_code == 404
    assert res.headers["content-type"].startswith("application/json")
    assert res.json() == {"message": "見つかりません"}


def test_api_and_docs_still_work(web):
    assert web.get("/api/health").json() == {"status": "ok"}
    assert web.get("/docs").status_code == 200
    assert "/api/expenses" in web.get("/openapi.json").json()["paths"]
    assert web.get("/redoc").status_code == 200


def test_without_dist_setting_root_is_404(db_path):
    with make_client() as c:
        res = c.get("/")
        assert res.status_code == 404 and res.json() == {"message": "見つかりません"}
        assert c.get("/abc").status_code == 404


def test_dist_setting_without_index_fails_to_start(tmp_path, monkeypatch):
    monkeypatch.setenv(config.WEB_DIST_ENV, str(tmp_path / "no-such-dist"))
    with pytest.raises(RuntimeError, match=config.WEB_DIST_ENV):
        create_app()


# ---- 配信しても、セキュリティは弱まらない ----

@pytest.mark.parametrize("path", ["/", "/abc", "/assets/app-123.js"])
def test_static_rejects_bad_host(web, path):
    assert web.get(path, headers={"Host": "evil.example"}).status_code == 400


@pytest.mark.parametrize("method", ["post", "put", "delete"])
@pytest.mark.parametrize("path", ["/", "/abc", "/index.html"])
def test_static_paths_reject_writes(web, method, path):
    assert getattr(web, method)(path).status_code == 403  # ヘッダーなしは、パスによらず 403
    assert getattr(web, method)(path, headers=WRITE).status_code in (404, 405)


def test_write_body_limit_applies_with_web(web, ids):
    res = web.post("/api/csv/preview", headers={**WRITE, "Content-Type": "application/json"},
                   content=b"x" * (6 * 1024 * 1024))
    assert res.status_code == 413


@pytest.fixture
def ids(db_path):
    return seed(db_path)


# ---- 配信先の Origin(書き込みだけに許可する) ----

def test_web_origin_not_allowed_by_default(web, ids, db_path):
    """既定では、5173 以外の Origin(Host と違うもの)からの書き込みは 403(従来どおり)。"""
    res = web.post("/api/expenses", headers={**WRITE, "Origin": "http://127.0.0.1:8080"},
                   json=NEW_EXPENSE)
    assert res.status_code == 403 and len(stored(db_path)) == 4


def test_same_origin_write_is_allowed(web, ids):
    """配信した画面からの書き込み(Origin と Host が同じ)は、従来どおり通る。"""
    with make_client("http://127.0.0.1:8080") as c:
        res = c.post("/api/expenses", headers={**WRITE, "Origin": "http://127.0.0.1:8080"},
                     json=NEW_EXPENSE)
    assert res.status_code == 201


@pytest.mark.parametrize("origin", ["http://localhost:8080", "http://127.0.0.1:8080"])
def test_web_origins_env_allows_writes(db_path, ids, monkeypatch, origin):
    monkeypatch.setenv(config.WEB_ORIGINS_ENV, "http://localhost:8080, http://127.0.0.1:8080")
    with make_client() as c:  # Host は 127.0.0.1(コンテナの中から見た宛先が違う場合を想定)
        res = c.post("/api/expenses", headers={**WRITE, "Origin": origin}, json=NEW_EXPENSE)
        assert res.status_code == 201
        res = c.post("/api/expenses", headers={**WRITE, "Origin": "http://evil.example"},
                     json=NEW_EXPENSE)
        assert res.status_code == 403
        res = c.post("/api/expenses", headers={"Origin": origin}, json=NEW_EXPENSE)
        assert res.status_code == 403  # ヘッダーは引き続き必須


def test_web_origins_do_not_widen_cors(db_path, monkeypatch):
    monkeypatch.setenv(config.WEB_ORIGINS_ENV, "http://127.0.0.1:8080")
    with make_client() as c:
        res = c.options("/api/expenses", headers={
            "Origin": "http://127.0.0.1:8080", "Access-Control-Request-Method": "POST"})
        assert res.headers.get("access-control-allow-origin") is None
        res = c.options("/api/expenses", headers={
            "Origin": "http://127.0.0.1:5173", "Access-Control-Request-Method": "POST"})
        assert res.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"


def test_web_origins_default_is_empty():
    assert config.web_origins() == []


@pytest.mark.parametrize("value", ["*", "http://evil.example:8080", "http://192.168.0.2:8080",
                                   "https://127.0.0.1:8080", "http://127.0.0.1:8080/path",
                                   "127.0.0.1:8080", "http://localhost.evil.example:8080"])
def test_web_origins_rejects_non_local(monkeypatch, value):
    monkeypatch.setenv(config.WEB_ORIGINS_ENV, value)
    with pytest.raises(ValueError, match=config.WEB_ORIGINS_ENV):
        config.web_origins()


def test_web_origins_parsing(monkeypatch):
    monkeypatch.setenv(config.WEB_ORIGINS_ENV, " http://localhost:8020 ,http://127.0.0.1:8020,, ")
    assert config.web_origins() == ["http://localhost:8020", "http://127.0.0.1:8020"]
