# マルチステージ:
#   frontend  … Node で Vue の画面をビルドする(最終イメージには入らない)
#   runtime   … Python の実行環境と一般ユーザー(web・streamlit の共通部分)
#   web       … API(FastAPI)+ ビルド済みの画面。docker-compose.yml の kakeibo-web(target: web)
#   streamlit … Streamlit 版。最後のステージなので、target を指定しない kakeibo サービスはこれを使う

# ---- 画面のビルド ----
FROM node:26-slim AS frontend
WORKDIR /build/frontend
# 依存を先に入れて、ビルドのキャッシュを効かせる。.npmrc の ignore-scripts=true もそのまま使う
COPY frontend/package.json frontend/package-lock.json frontend/.npmrc ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---- Python の実行環境(共通) ----
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# 依存は requirements.txt から(コードより先に入れて、ビルドのキャッシュを効かせる)
COPY requirements.txt .
RUN pip install -r requirements.txt

# 一般ユーザー。UID/GID は Linux でホストの ./data の所有者に合わせられるよう引数にする
ARG APP_UID=1000
ARG APP_GID=1000
RUN groupadd --gid "${APP_GID}" app \
    && useradd --uid "${APP_UID}" --gid app --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /app/data \
    && chown app:app /app/data

# アプリ本体だけをコピーする(data/ は .dockerignore で除外し、実行時にボリュームでマウントする)
COPY --chown=app:app src/ ./src/

# ---- API + 画面(kakeibo-web) ----
FROM runtime AS web

# - DB は実行時にマウントする /app/data に置く
# - KAKEIBO_WEB_DIST: API が "/" で画面を配信する(/api・/docs はそのまま)
ENV KAKEIBO_DB=/app/data/kakeibo.db \
    KAKEIBO_WEB_DIST=/app/frontend/dist

# ビルド結果(dist)だけを持ってくる。Node 本体・node_modules・画面のソースは入れない。
# 所有者は root のまま(実行ユーザーからは書き換えられない)
COPY --from=frontend /build/frontend/dist/ ./frontend/dist/

USER app

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3)"]

# コンテナの外から届くよう 0.0.0.0 で待ち受ける(公開範囲は docker-compose.yml で 127.0.0.1 に限定)。
# SQLite なのでワーカーは1つ
CMD ["uvicorn", "kakeibo.api.main:app", "--app-dir", "src", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]

# ---- Streamlit 版(kakeibo。最後のステージ = 既定) ----
FROM runtime AS streamlit

ENV \
    # Streamlit の設定(アプリの .streamlit/config.toml には手を入れず、ここで上書きする)
    # - コンテナの外から届くよう 0.0.0.0 で待ち受ける(公開範囲は docker-compose.yml で 127.0.0.1 に限定)
    # - headless: 初回のメールアドレス入力を出さない・ブラウザを開かない
    # - 利用統計を送らない
    # - ファイル監視は不要(コードはイメージに固定)
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_PORT=8501 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    STREAMLIT_SERVER_FILE_WATCHER_TYPE=none

COPY --chown=app:app app.py ./
COPY --chown=app:app .streamlit/ ./.streamlit/

USER app

EXPOSE 8501

# curl は slim イメージにないので、Python で Streamlit のヘルスチェック用 URL を叩く
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=3)"]

CMD ["streamlit", "run", "app.py"]
