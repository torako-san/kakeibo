# kakeibo(支出管理アプリ)

Streamlit + SQLite で動く、個人用の支出管理アプリです。

## Docker で動かす

前提: Docker Desktop(Docker Compose v2)が入っていること。

### 起動

```sh
docker compose up --build -d
```

ブラウザで <http://localhost:8501> を開きます。

- 初回、または Dockerfile・requirements.txt・アプリのコードを変えたときは `--build` を付けます。
- `-d` を付けないと、ログを表示したまま前面で動きます(Ctrl+C で停止)。
- 起動できたかは `docker compose ps` で確認できます。`STATUS` が `healthy` になれば準備完了です。
- ログは `docker compose logs -f` で見られます。

### 停止

```sh
docker compose stop      # 一時停止(コンテナは残る)。再開は docker compose start
docker compose down      # 停止してコンテナを削除する。データ(./data)は消えない
```

`restart: unless-stopped` にしているので、自分で止めない限り、Docker Desktop の再起動後も自動で起動します。

### データの保存場所

- データベースは、このフォルダの **`./data/kakeibo.db`**(Mac 側のファイル)です。
  コンテナの `/app/data` にマウントしているので、`docker compose down` でコンテナを削除しても、
  イメージを作り直しても残ります。
- イメージの中にはデータを入れていません(`.dockerignore` で `data/` を除外)。
- `./data` を消すと、データも消えます。

### バックアップ

**方法1: 止めてからコピーする(いちばん確実)**

```sh
docker compose stop
mkdir -p backup
cp data/kakeibo.db "backup/kakeibo-$(date +%Y%m%d-%H%M%S).db"
docker compose start
```

**方法2: 動かしたままバックアップする**

SQLite のバックアップ機能を使うので、使用中でも壊れないコピーが取れます。

```sh
docker compose exec kakeibo python -c "import sqlite3; s = sqlite3.connect('data/kakeibo.db'); d = sqlite3.connect('data/kakeibo-backup.db'); s.backup(d); d.close(); s.close()"
mkdir -p backup
mv data/kakeibo-backup.db "backup/kakeibo-$(date +%Y%m%d-%H%M%S).db"
```

**戻すとき**は、止めてからファイルを置き換えます。

```sh
docker compose stop
cp backup/kakeibo-YYYYMMDD-HHMMSS.db data/kakeibo.db
docker compose start
```

アプリの「CSV」カードから、全件を CSV でダウンロードしておくこともできます(Excel で開けます)。

### 公開範囲

- ポートは `127.0.0.1:8501` にだけ公開しています。この Mac からしか開けず、LAN の他の機器からは接続できません。
- コンテナの中の Streamlit は `0.0.0.0` で待ち受けますが、これはコンテナの外(Mac)から届くようにするためです。
  公開範囲は `docker-compose.yml` の `ports` で 127.0.0.1 に限定しています。
- Streamlit の利用統計は送信しません。初回のメールアドレス入力も出ません(Dockerfile の環境変数で設定)。

### 注意

- Docker 版とローカル版(`streamlit run app.py`)は、同じ `data/kakeibo.db` を使います。
  同じポート(8501)を使うので、**同時には起動しないでください**。
- Linux でホストの `./data` に書き込めない場合は、自分の UID/GID でビルドします:
  `docker compose build --build-arg APP_UID=$(id -u) --build-arg APP_GID=$(id -g)`

## ローカルで動かす(開発用)

```sh
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py   # http://localhost:8501
pytest                 # テスト
```

DB ファイルの場所は、環境変数 `KAKEIBO_DB` で変えられます(未指定なら `data/kakeibo.db`。
以前の `KAKEIBO_DB_PATH` も使えます)。例: `KAKEIBO_DB=/tmp/test.db streamlit run app.py`

## API(FastAPI)を動かす

将来の画面(Vue)向けの JSON API です。詳しくは [docs/api.md](docs/api.md) を見てください。

```sh
source .venv/bin/activate
uvicorn kakeibo.api.main:app --host 127.0.0.1 --port 8000 --app-dir src
```

- **`--app-dir src` が必要な理由**: パッケージが `src/` の下にあるためです(`PYTHONPATH=src uvicorn kakeibo.api.main:app ...` でも動きます)。
- **`--host` は必ず `127.0.0.1` にしてください**。`0.0.0.0` にすると、同じ Wi-Fi の他の機器から見えてしまいます。
  - なお API は Host ヘッダーも `localhost` / `127.0.0.1` に限定しているので、他の名前での接続は 400 になります。
- 仕様書(Swagger UI)は <http://127.0.0.1:8000/docs> です。そこから各エンドポイントを試せます。
  - 書き込み系は、入力欄 `x-kakeibo-client` に `web` を入れてから実行してください。
- Streamlit 版と同時に動かせます。どちらも同じ `data/kakeibo.db` を使い、片方で登録した支出はもう片方にも表示されます。
- 環境変数:
  - `KAKEIBO_DB`: DB ファイルの場所です。
  - `KAKEIBO_CORS_ORIGINS`: 許可する画面の Origin です。カンマ区切りで、既定は `http://localhost:5173,http://127.0.0.1:5173`。`*` は指定できません。

curl で試す例(書き込み系には `X-Kakeibo-Client: web` ヘッダーが必要です。ないと 403 になります):

```sh
curl http://127.0.0.1:8000/api/expenses?limit=10
curl -X POST http://127.0.0.1:8000/api/expenses \
  -H 'Content-Type: application/json' -H 'X-Kakeibo-Client: web' \
  -d '{"date": "2026-12-06", "amount": "1,200", "category_id": 1, "memo": "ランチ"}'
```

### OpenAPI の仕様を書き出す(Vue の型の自動生成に使う)

サーバーを起動せずに書き出せます。

```sh
PYTHONPATH=src python -c "import json; from kakeibo.api.main import app; print(json.dumps(app.openapi(), ensure_ascii=False, indent=2))" > docs/openapi.json
```

起動中のサーバーから取ることもできます。

```sh
curl -s http://127.0.0.1:8000/openapi.json -o docs/openapi.json
```

## Vue 版の画面(開発中)

`frontend/` に Vue 3 + TypeScript の画面があります。月ナビ・サマリー・予算・グラフと、明細の一覧・検索・登録・編集・削除ができます
(予算の設定と CSV は、まだ Streamlit 版で行います)。Streamlit 版と同時に使え、同じ DB を見ます。

初回だけ、Node.js(v20 以上)で依存を入れます(`package-lock.json` の版をそのまま入れる `npm ci` を使います)。

```sh
cd frontend
npm ci
```

ターミナルを2つ開いて、それぞれで起動します。

```sh
# ターミナル1: API(リポジトリの直下で)
source .venv/bin/activate
uvicorn kakeibo.api.main:app --host 127.0.0.1 --port 8000 --app-dir src
```

```sh
# ターミナル2: Vue の開発サーバー(127.0.0.1:5173 だけで待ち受けます)
cd frontend
npm run dev
```

ブラウザで <http://127.0.0.1:5173/> を開きます。

- 画面からの `/api` へのリクエストは、Vite の開発サーバーが `http://127.0.0.1:8000` へ転送します(同一オリジンに見えるので、CORS は使いません)。
- API を起動していないと、画面に「API サーバーに接続できません」と出ます。API を起動してから「再読み込み」を押してください。
- `npm run dev` は `--host 127.0.0.1` 固定です。`--host` を変えて外部に公開しないでください。

その他のコマンド(`frontend/` で実行):

| コマンド | 内容 |
|---|---|
| `npm test` | テスト(vitest) |
| `npm run typecheck` | 型検査(vue-tsc) |
| `npm run build` | 型検査とビルド(`dist/` に出力) |
| `npm run gen:api` | `docs/openapi.json` から API の型(`src/api/schema.d.ts`)を作り直す |

API を変えたときは、上の「OpenAPI の仕様を書き出す」で `docs/openapi.json` を更新してから `npm run gen:api` を実行します。

- 依存の版は `package.json` で固定し、`package-lock.json` もコミットします。
- `frontend/.npmrc` で `ignore-scripts=true`(インストール時にパッケージのスクリプトを実行しない)にしています。
