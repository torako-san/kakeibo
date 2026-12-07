"""Docker の設定の決まり(公開範囲・非 root・データをイメージに入れない)を、ファイルの中身で確かめる。

実際のビルド・起動は、手動の確認(docs/docker.md)で行う。
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")
DOCKERIGNORE = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()


def service_block(name: str) -> str:
    """docker-compose.yml から、1つのサービスの部分(インデント2のキーから次のキーまで)を取り出す。"""
    match = re.search(rf"^  {re.escape(name)}:\n(.*?)(?=^  \S|^\S|\Z)", COMPOSE, re.M | re.S)
    assert match, f"サービス {name} がない"
    return match.group(1)


def stage(name: str) -> str:
    match = re.search(rf"^FROM \S+ AS {name}\n(.*?)(?=^FROM |\Z)", DOCKERFILE, re.M | re.S)
    assert match, f"ステージ {name} がない"
    return match.group(1)


def test_ports_are_published_only_on_localhost():
    ports = re.findall(r'^\s+- "([^"]+)"\s*$', COMPOSE, re.M)
    published = [p for p in ports if p.count(":") >= 2 or p.startswith("127.")]
    assert published, "公開ポートが見つからない"
    for p in published:
        assert p.startswith("127.0.0.1:"), p
    assert "0.0.0.0" not in COMPOSE


def test_existing_streamlit_service_is_unchanged():
    block = service_block("kakeibo")
    assert "image: kakeibo:latest" in block
    assert "container_name: kakeibo" in block
    assert '"127.0.0.1:8501:8501"' in block
    assert "- ./data:/app/data" in block
    assert "target:" not in block  # 既定(最後)のステージ = Streamlit


def test_web_service():
    block = service_block("kakeibo-web")
    assert '"127.0.0.1:${KAKEIBO_WEB_PORT:-8080}:8000"' in block
    assert "target: web" in block
    assert "/app/data" in block and "./data" in block
    assert "restart: unless-stopped" in block
    assert "healthcheck:" in block and "/api/health" in block
    assert "no-new-privileges:true" in block
    assert not re.search(r"^\s+container_name:", block, re.M)  # 別のプロジェクト名(-p)で並べて動かせるように
    assert not re.search(r"^\s+image:", block, re.M)  # 既存の kakeibo:latest を上書きしない
    # 配信先の Origin を、公開するポートに合わせる
    assert "KAKEIBO_WEB_ORIGINS" in block and "${KAKEIBO_WEB_PORT:-8080}" in block


def test_dockerfile_stages():
    assert re.search(r"^FROM node:\S+ AS frontend$", DOCKERFILE, re.M)
    front = stage("frontend")
    assert "npm ci" in front and "npm run build" in front
    assert "--ignore-scripts=false" not in front

    web = stage("web")
    assert "COPY --from=frontend" in web and "frontend/dist" in web
    copies = re.findall(r"^COPY .*$", web, re.M)
    assert not any("node_modules" in c for c in copies)
    assert "uvicorn" in web and '"--workers", "1"' in web
    assert "/api/health" in web
    assert "KAKEIBO_WEB_DIST" in web

    # 最後のステージは Streamlit(既存の kakeibo サービスは target なしでこれを使う)
    last_from = re.findall(r"^FROM .*$", DOCKERFILE, re.M)[-1]
    assert last_from.endswith("AS streamlit")
    assert 'CMD ["streamlit", "run", "app.py"]' in stage("streamlit")


def test_runtime_stages_run_as_non_root():
    base = stage("runtime")
    assert "useradd --uid" in base and 'ARG APP_UID=1000' in base
    for name in ("web", "streamlit"):
        users = re.findall(r"^USER (\S+)", stage(name), re.M)
        assert users and users[-1] == "app", name


def test_dockerignore_excludes_data_and_secrets():
    entries = {line.strip() for line in DOCKERIGNORE if line.strip() and not line.startswith("#")}
    for required in ("data/", "*.db", "**/*.db", "backup/", ".git/", ".venv/", "frontend/node_modules/",
                     "**/node_modules/", "frontend/dist/", ".env"):
        assert required in entries, required
