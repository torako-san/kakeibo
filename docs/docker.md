# Docker での動かし方(詳細)

起動・停止・バックアップの基本は [README.md](../README.md) の「Docker で動かす」を見てください。
ここでは、イメージの作りと、セキュリティの決まり、確認の手順をまとめます。

## サービス

| サービス | Dockerfile のステージ | コンテナ内のポート | 公開(既定) | 中身 |
|---|---|---|---|---|
| `kakeibo` | `streamlit`(最後のステージ。`target` なし) | 8501 | `127.0.0.1:8501` | Streamlit 版 |
| `kakeibo-web` | `web` | 8000 | `127.0.0.1:${KAKEIBO_WEB_PORT:-8080}` | API(FastAPI)+ Vue 版の画面 |

どちらも `./data` を `/app/data` にマウントし、同じ `kakeibo.db` を使います(SQLite のロック待ちは 5 秒)。

## イメージの作り(マルチステージ)

```
frontend (node:26-slim)  : npm ci → npm run build(型検査 + ビルド)→ frontend/dist
runtime  (python:3.12-slim): requirements.txt・一般ユーザー app(UID 1000)・src/
├─ web      : runtime + frontend/dist だけ。uvicorn(ワーカー1つ)
└─ streamlit: runtime + app.py・.streamlit/。streamlit run app.py
```

- `npm ci` は `frontend/.npmrc` の `ignore-scripts=true` のまま実行します(パッケージのスクリプトを動かさない)。
- 最終イメージ(web)には、Node 本体・node_modules・画面のソースは入りません。dist は root の持ち物で、実行ユーザーは書き換えられません。
- `.dockerignore` で、`data/`・`*.db`(下の階層も)・`backup/`・`.git/`・`.venv/`・`node_modules/`・`frontend/dist/`・`.env` を除外しています。

## 画面の配信(kakeibo-web)

API は、環境変数 `KAKEIBO_WEB_DIST`(web ステージでは `/app/frontend/dist`)を指定したときだけ、画面を配信します
(`src/kakeibo/api/web.py`)。未指定(ローカルの開発)では、これまでどおり API だけです。

| パス | 応答 |
|---|---|
| `/api/...` | API(これまでどおり)。存在しないパスは 404 の JSON `{"message": "見つかりません"}` |
| `/docs`・`/redoc`・`/openapi.json` | API の説明(これまでどおり) |
| `/assets/...` などのファイル | dist の中のファイル。無ければ 404 の JSON |
| それ以外(`/`・`/abc` など、拡張子のないパス) | `index.html`(画面は SPA) |

- 配信はルーターの後ろに置いているので、`/api`・`/docs` を隠しません。
- ミドルウェア(Host の検証・書き込み系のヘッダーと Origin の確認・5MB の上限)は、画面の配信にもかかります。
- dist の外のファイルは返しません(`..` やシンボリックリンクで外に出られない)。
- 画面の応答には `X-Frame-Options: DENY`・`Content-Security-Policy: frame-ancestors 'none'`(他のサイトに埋め込ませない)と
  `X-Content-Type-Options: nosniff` を付けます。`index.html` は `Cache-Control: no-cache`、`/assets/` は長くキャッシュします。

## 書き込みの Origin

画面と API が同じオリジン(`http://127.0.0.1:8080`)になるので、ブラウザは書き込みに `Origin: http://127.0.0.1:8080` を付けます。

- `KAKEIBO_WEB_ORIGINS`(カンマ区切り)に書いた Origin は、書き込みの Origin 確認で許可します。
  `docker-compose.yml` で、`http://127.0.0.1:<ポート>,http://localhost:<ポート>` を自動で設定しています。
- 受け付けるのは `http://127.0.0.1[:ポート]` と `http://localhost[:ポート]` だけです(それ以外は起動しません)。
- CORS は広げません(CORS の許可は、これまでどおり `KAKEIBO_CORS_ORIGINS`。既定は Vue の開発サーバー 5173)。
- 未指定(既定)なら、これまでどおりです。`X-Kakeibo-Client: web` ヘッダーは、引き続き必須です。

## コンテナの制限(kakeibo-web)

- 一般ユーザー `app`(UID 1000)で動かす
- `read_only: true`(書き込めるのは、マウントした `/app/data` と tmpfs の `/tmp` だけ)
- `cap_drop: ALL`・`no-new-privileges:true`
- ヘルスチェック: コンテナの中から `http://127.0.0.1:8000/api/health`

## 本物のデータに触れずに確認する手順

本物の `./data` や、動かしているコンテナに影響しないよう、別のプロジェクト名・ポート・一時 DB で確認します。
`KAKEIBO_DATA_DIR` で、マウントする DB のフォルダを変えられます(既定 `./data`)。

```sh
lsof -nP -iTCP:8020 -sTCP:LISTEN          # 何も出ないこと(ポートが空いている)
docker compose -p kakeibo-e2e ps -a        # 何も出ないこと
T=$(mktemp -d)

export KAKEIBO_WEB_PORT=8020 KAKEIBO_DATA_DIR=$T
docker compose -p kakeibo-e2e config kakeibo-web | grep -E "source:|published:"   # 一時フォルダと 8020 になっていること
docker compose -p kakeibo-e2e build kakeibo-web            # サービス名を必ず付ける(kakeibo:latest を作り直さない)
docker compose -p kakeibo-e2e up -d --no-deps kakeibo-web
docker compose -p kakeibo-e2e ps                           # healthy になること
docker inspect kakeibo-e2e-kakeibo-web-1 --format '{{range .Mounts}}{{.Source}}{{end}}'   # 一時フォルダであること

# ブラウザで http://127.0.0.1:8020/ を開いて確認する

docker compose -p kakeibo-e2e down                         # -p を必ず付ける
rm -rf "$T"; unset KAKEIBO_WEB_PORT KAKEIBO_DATA_DIR
```

イメージに DB や Node が入っていないこと、実行ユーザーが一般ユーザーであることは、次で確かめられます。

```sh
docker run --rm --network none --entrypoint sh kakeibo-e2e-kakeibo-web -c \
  'id; find / -xdev \( -name "*.db" -o -name node_modules \) 2>/dev/null; command -v node || echo "node なし"'
```

確認用のイメージ(`kakeibo-e2e-kakeibo-web`)が不要になったら `docker image rm kakeibo-e2e-kakeibo-web` で消せます。
