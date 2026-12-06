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
