# kakeibo(支出管理アプリ)

Streamlit + SQLite で動く、個人用の支出管理アプリです。

## Docker で動かす

前提: Docker Desktop(Docker Compose v2)が入っていること。

`docker-compose.yml` には、2つのサービスがあります。どちらも同じ DB(`./data/kakeibo.db`)を使います。

| サービス | 画面 | URL(既定) |
|---|---|---|
| `kakeibo-web` | Vue 版の画面 + API(FastAPI)。1つのポートで動く | <http://127.0.0.1:8080/>(API は `/api`、API の説明は `/docs`) |
| `kakeibo` | Streamlit 版 | <http://localhost:8501> |

詳しい仕組み(イメージの作り・セキュリティ・確認の手順)は [docs/docker.md](docs/docker.md) を見てください。

### 起動

```sh
docker compose up --build -d                # 両方を起動する
docker compose up --build -d kakeibo-web    # Vue 版(+API)だけ
docker compose up --build -d kakeibo        # Streamlit 版だけ
```

ブラウザで <http://127.0.0.1:8080/>(Vue 版)か <http://localhost:8501>(Streamlit 版)を開きます。

- 初回、または Dockerfile・requirements.txt・アプリのコードを変えたときは `--build` を付けます。
- `-d` を付けないと、ログを表示したまま前面で動きます(Ctrl+C で停止)。
- 起動できたかは `docker compose ps` で確認できます。`STATUS` が `healthy` になれば準備完了です。
- ログは `docker compose logs -f` で見られます(`docker compose logs -f kakeibo-web` で1つだけ)。
- `kakeibo-web` のイメージのビルドでは、Node.js で画面をビルドします(Node 本体と node_modules は最終イメージに入りません)。

### ポートを変える(Vue 版)

`kakeibo-web` のポートは、環境変数 `KAKEIBO_WEB_PORT` で変えられます(既定 8080)。127.0.0.1 にだけ公開します。

```sh
KAKEIBO_WEB_PORT=8090 docker compose up -d kakeibo-web   # http://127.0.0.1:8090/
```

毎回指定しないときは、このフォルダの `.env` に `KAKEIBO_WEB_PORT=8090` と書きます。
書き込みの Origin 確認(`KAKEIBO_WEB_ORIGINS`)も、同じポートに自動で合わせます。

### 停止

```sh
docker compose stop      # 一時停止(コンテナは残る)。再開は docker compose start
docker compose down      # 停止してコンテナを削除する。データ(./data)は消えない
docker compose stop kakeibo-web   # 1つだけ止める(再開は docker compose start kakeibo-web)
```

`restart: unless-stopped` にしているので、自分で止めない限り、Docker Desktop の再起動後も自動で起動します。

### データの保存場所

- データベースは、このフォルダの **`./data/kakeibo.db`**(Mac 側のファイル)です。`kakeibo` と `kakeibo-web` で共有します。
  コンテナの `/app/data` にマウントしているので、`docker compose down` でコンテナを削除しても、
  イメージを作り直しても残ります。
- イメージの中にはデータを入れていません(`.dockerignore` で `data/`・`*.db`・`backup/` を除外)。
- `./data` を消すと、データも消えます。

### バックアップ

`scripts/backup.sh` で、整合したバックアップを日付つきで保存します。

```sh
scripts/backup.sh                    # ラベル auto(定期実行用。prune_backups.sh の整理の対象)
scripts/backup.sh before-upgrade     # 手動のラベル(整理では消さない)
```

- 保存先は `~/dev/backup/`(環境変数 `KAKEIBO_BACKUP_DIR` で変更)。ファイル名は `kakeibo-YYYYMMDD-HHMMSS-<ラベル>.db` です。
- Docker の `kakeibo-web` が動いていれば、`docker compose exec` でコンテナの中から SQLite の backup API でコピーします(使用中でも壊れない)。
  動いていなければ `./data/kakeibo.db` を、`sqlite3` の `.backup` で読み取り専用で開いてコピーします
  (ローカルの Streamlit などが書き込み中でも、壊れたコピーになりません)。
  `KAKEIBO_BACKUP_MODE=docker` / `file` で、方法を固定できます(既定 `auto`)。
- 保存後に `PRAGMA integrity_check` の結果と、明細・全体予算・カテゴリ予算の件数を表示します。
- 失敗したら、作りかけのファイルだけを消し、0 以外で終了します。既存のバックアップには触れません。
- ラベルは英数字で始まり、英数字と `-` `_` `.` だけを使えます。
- 必要なもの: `sqlite3` コマンド(macOS に標準で入っています)。

### 復元

1. **現在の DB を別名で退避する**(動いたままで整合したコピーが取れます)

   ```sh
   scripts/backup.sh before-restore
   ```

2. **コンテナを止める**(ローカルで `streamlit run` や API を動かしているときは、それも止めます)

   ```sh
   docker compose stop
   ```

3. **バックアップをコピーする**

   ```sh
   ls -t ~/dev/backup/                       # 戻したいファイルを選ぶ
   ls data/                                  # kakeibo.db-journal・-wal・-shm があれば、別の場所へ移しておく
   cp ~/dev/backup/kakeibo-YYYYMMDD-HHMMSS-auto.db data/kakeibo.db
   ```

4. **起動する**

   ```sh
   docker compose start
   docker compose ps                         # healthy になるまで待つ
   ```

5. **件数を確認する**(バックアップを取ったときに表示された件数と同じか)

   ```sh
   sqlite3 -readonly data/kakeibo.db \
     "SELECT COUNT(*) FROM expenses; SELECT COUNT(*) FROM total_budget; SELECT COUNT(*) FROM category_budgets;"
   ```

   画面(<http://127.0.0.1:8080/>)でも、明細と予算を確かめます。
   おかしいときは、1. で退避した `kakeibo-…-before-restore.db` を、同じ手順で戻します。

### 古いバックアップの整理

`scripts/prune_backups.sh` は、ラベル `auto` のバックアップだけを対象に、直近 N 個(既定 14)を残して古いものを消します。

```sh
scripts/prune_backups.sh                  # 既定は dry-run(消す候補を表示するだけ)
scripts/prune_backups.sh --keep 30        # 30 個残す場合の候補を表示
scripts/prune_backups.sh --apply          # 実際に消す(直近 14 個を残す)
```

- 名前がちょうど `kakeibo-YYYYMMDD-HHMMSS-auto.db` の通常のファイルだけが対象です。
  手動のラベル(`before-upgrade` など)・その他のファイル・シンボリックリンクは、消しません。
- 新しさはファイル名の日時で決めます。`--keep` は 1 以上です。

### 定期実行(登録は各自で)

スクリプトは登録しません。使う場合は、例えば次のようにします(パスは自分の環境に合わせます)。

- **cron**(`crontab -e`): 毎日 3:00 にバックアップし、3:10 に整理する

  ```
  0 3 * * *  cd $HOME/dev/kakeibo && PATH=/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin scripts/backup.sh >> $HOME/dev/backup/backup.log 2>&1
  10 3 * * * cd $HOME/dev/kakeibo && scripts/prune_backups.sh --apply >> $HOME/dev/backup/backup.log 2>&1
  ```

- **launchd**: `~/Library/LaunchAgents/` に plist を置き、`ProgramArguments` に `scripts/backup.sh` の絶対パス、
  `StartCalendarInterval` に時刻、`EnvironmentVariables` の `PATH` に `docker` のある場所(`/usr/local/bin` など)を書きます。

`PATH` に `docker` がない・Docker Desktop が止まっているときは、自動でファイルからのコピーになります(その旨を表示します)。
Mac がスリープ中の時刻は、cron では実行されません(launchd は起きたときに実行します)。

アプリの「CSV」カードから、全件を CSV でダウンロードしておくこともできます(Excel で開けます)。

### 公開範囲

- ポートは `127.0.0.1:8501`(Streamlit 版)と `127.0.0.1:8080`(Vue 版。`KAKEIBO_WEB_PORT` で変更)にだけ公開しています。この Mac からしか開けず、LAN の他の機器からは接続できません。
- コンテナの中の Streamlit・API は `0.0.0.0` で待ち受けますが、これはコンテナの外(Mac)から届くようにするためです。
  公開範囲は `docker-compose.yml` の `ports` で 127.0.0.1 に限定しています。
- Streamlit の利用統計は送信しません。初回のメールアドレス入力も出ません(Dockerfile の環境変数で設定)。

### 注意

- Docker 版とローカル版(`streamlit run app.py`)は、同じ `data/kakeibo.db` を使います。
  同じポート(8501)を使うので、**同時には起動しないでください**。
- Vue 版(`kakeibo-web`)は 8080 を使うので、ローカルの開発サーバー(API 8000・Vite 5173)とは重なりません。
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

`frontend/` に Vue 3 + TypeScript の画面があります。Streamlit 版と同時に使え、同じ DB を(API を通して)見ます。

できること:

- 月の切り替え・サマリー・予算の進み具合・グラフ(カテゴリ別・月別推移)
- 明細の一覧・検索(キーワード・カテゴリ・期間)・登録・編集・削除(まとめて削除も)
- 予算の設定(「予算を設定」。空欄にして保存すると、その予算は削除されます)
- CSV の書き出し(表示中の明細 / 全件。UTF-8 BOM 付き)と取り込み(内容を確認してから取り込む。5MB まで)

### はじめに(初回だけ)

Node.js(v20 以上)で依存を入れます。`package-lock.json` の版をそのまま入れる `npm ci` を使います。

```sh
cd frontend
npm ci
```

### 起動(開発用)

ターミナルを2つ開いて、それぞれで起動します。

```sh
# ターミナル1: API(リポジトリの直下で。127.0.0.1:8000)
source .venv/bin/activate
uvicorn kakeibo.api.main:app --host 127.0.0.1 --port 8000 --app-dir src
```

```sh
# ターミナル2: Vue の開発サーバー(frontend/ で。127.0.0.1:5173)
cd frontend
npm run dev
```

ブラウザで <http://127.0.0.1:5173/> を開きます。

- 画面からの `/api` へのリクエストは、Vite が API へ転送します(同一オリジンに見えるので、CORS は使いません)。
- 転送先は環境変数 `KAKEIBO_API_URL` で変えられます(未指定なら `http://127.0.0.1:8000`)。
  `127.0.0.1` か `localhost` の `http://ホスト:ポート` だけを受け付けます。
  例: `KAKEIBO_API_URL=http://127.0.0.1:8010 npm run dev`
- API を起動していないと、画面に「API サーバーに接続できません」と出ます。API を起動してから「再読み込み」を押してください。
- `npm run dev` は `127.0.0.1` だけで待ち受けます。`--host` を変えて外部に公開しないでください。

### ビルド

```sh
cd frontend
npm run build     # 型検査(vue-tsc)のあと、dist/ に出力
npm run preview   # ビルドした dist/ を 127.0.0.1:4173 で確認する(/api の転送は開発サーバーと同じ)
```

### API の型を作り直す

API を変えたら、次の順で画面の型(`frontend/src/api/schema.d.ts`)を更新します。

1. 上の「OpenAPI の仕様を書き出す」で `docs/openapi.json` を更新する
2. `frontend/` で `npm run gen:api` を実行する
3. `npm run typecheck` で、型の食い違いがないか確かめる

### コマンドの一覧(`frontend/` で実行)

| コマンド | 内容 |
|---|---|
| `npm run dev` | 開発サーバー(127.0.0.1:5173) |
| `npm test` | テスト(vitest) |
| `npm run typecheck` | 型検査(vue-tsc) |
| `npm run build` | 型検査とビルド(`dist/` に出力) |
| `npm run preview` | ビルドの確認(127.0.0.1:4173) |
| `npm run gen:api` | `docs/openapi.json` から API の型を作り直す |

### 依存の管理

- 依存の版は `package.json` で固定し、`package-lock.json` もコミットします。
- `frontend/.npmrc` で `ignore-scripts=true`(インストール時にパッケージのスクリプトを実行しない)にしています。
