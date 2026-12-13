# kakeibo(支出管理アプリ)

毎日の支出を記録して、**月ごとの合計・予算の使い具合・カテゴリ別の内訳・月別の推移**を1画面で確かめる、個人用の家計簿アプリです。

- 画面は **Vue 3 + TypeScript**、API は **FastAPI**、データは **SQLite**。`docker compose` の1コマンドで、手元の Mac だけで動きます(127.0.0.1 限定・認証なし)。
- 最初は Streamlit の1ファイルで作り、サービス層の分離 → API → Vue の画面 → Docker と、段階的に作り替えました(各段階にタグを付けています)。
- テストは pytest 756件・vitest 179件。バックアップ・復元のスクリプトもあります。

![一覧の画面(デモ用のダミーデータ)](docs/images/overview-wide.png)

<table>
  <tr>
    <td width="50%"><img src="docs/images/budget-dialog-wide.png" alt="予算の設定ダイアログ"><br>予算の設定</td>
    <td width="50%"><img src="docs/images/csv-preview-wide.png" alt="CSV取り込みのプレビュー"><br>CSV の取り込み(取り込む前に重複・エラーを確認)</td>
  </tr>
  <tr>
    <td><img src="docs/images/trend-wide.png" alt="月別推移のグラフ"><br>月別推移(赤い破線は全体予算)</td>
    <td>
      <img src="docs/images/expenses-narrow.png" alt="狭い画面の明細" width="24%">
      <img src="docs/images/budget-dialog-narrow.png" alt="狭い画面の予算ダイアログ" width="24%">
      <img src="docs/images/trend-narrow.png" alt="狭い画面の月別推移" width="24%">
      <img src="docs/images/csv-preview-narrow.png" alt="狭い画面のCSV取り込みプレビュー" width="24%"><br>
      狭い画面(幅 390px)
    </td>
  </tr>
</table>

スクリーンショットは、すべて `scripts/seed_demo.py` で作ったダミーデータです(実在の店名・個人のデータは含みません)。

## 主な機能

| 機能 | 内容 |
|---|---|
| 月のサマリー | 月を切り替えて、支出合計・件数・前月比(金額と%)を表示 |
| 予算 | 全体とカテゴリ別の月額予算。使用率で「余裕」「注意(80%以上)」「超過」を色分けし、残り・超過額を表示 |
| グラフ | カテゴリ別の内訳(ドーナツ)と、月別推移(6か月・12か月・全期間。全体予算の線つき) |
| 明細 | 一覧・ページ送り、キーワード(メモ)・カテゴリ・期間での絞り込み、登録・編集・まとめて削除 |
| CSV | 書き出し(表示中の明細 / 全件、UTF-8 BOM 付き)。取り込み(UTF-8 / Shift_JIS、5MB まで。プレビューで重複・エラー行を確認してから取り込む) |
| 狭い画面 | 画面幅に合わせて1列に並べ替え |
| バックアップ | 使用中でも整合したバックアップを取るスクリプトと、古い自動バックアップの整理スクリプト |

## 技術スタック

| 技術 | 役割 | 選んだ理由 |
|---|---|---|
| Python 3.12 | バックエンド全般 | これまで触れる機会がなかった。スクリプト言語の代表格として一度学びたいと考え、実用品を作りながら身につける題材にした |
| SQLite(標準の `sqlite3`) | データ保存 | データ量が小規模でシンプルなため。1ファイルで動き、バックアップもファイルのコピーで済む |
| FastAPI + pydantic | API | フレームワークの一つとして、成果物を作る個人規模の開発に適していると技術面から判断した(型に基づく入力チェックと、API仕様(OpenAPI)の自動生成が使える点) |
| Vue 3 + TypeScript + Vite | 画面 | よく使うサービスの募集要項で名前を見かけて気になっていたが、触れたことがなかった。調べた結果、小規模なアプリに適していると判断した。TypeScriptも触れたことがなく、AIの説明を確認しながら動作確認を進めるうえで、学習コストは低いと考えて採用した |
| Apache ECharts | 月別推移・カテゴリ別のグラフ | グラフの種類と設定が豊富。必要なときだけ読み込む形(遅延読み込み)にして、初期表示を重くしない作りにした |
| pandas | 集計(`src/kakeibo/analytics.py`) | 月別・カテゴリ別の集計を短く書ける |
| Streamlit | 最初の画面(`app.py`。今も動く) | Python だけで画面を素早く作り、必要な機能を先に固めるため |
| Docker / Docker Compose | 起動と配布 | 以前の業務で使った経験があるが、個人の学習では使う機会が少なかったため、学び直したかった。環境の差をなくし、`docker compose up` で起動できる |
| pytest / vitest | テスト | Python 側と画面側で、それぞれ標準的なテストの道具 |

## アーキテクチャ

呼び出しは上から下への一方向だけです。下の層が上の層を呼ぶことはありません。

```mermaid
flowchart TB
  subgraph L1["① ブラウザ"]
    vue["Vue 3 の画面<br/>frontend/"]
  end
  subgraph L2["② API 層"]
    api["FastAPI<br/>src/kakeibo/api/"]
  end
  subgraph L3["③ サービス層"]
    svc["検証・集計・トランザクション<br/>src/kakeibo/services/"]
  end
  subgraph L4["④ DB 層"]
    dbpy["SQL(プレースホルダのみ)<br/>db.py・db_ext.py"]
    sqlite[("SQLite<br/>data/kakeibo.db")]
  end
  st["Streamlit 版<br/>app.py・ui/"]

  vue -- "HTTP /api(JSON)" --> api
  api -- "schemas.py の dataclass" --> svc
  st --> svc
  svc --> dbpy --> sqlite
```

- **API 層**は services/ だけを呼び、db.py を import しません。pydantic は API の境界(`api/models.py`)だけで使い、サービス層には `schemas.py` の frozen な dataclass で渡します。
- **サービス層**は入力の検証・集計・エラーの変換を行います。DB のエラーは `errors.py` の例外(ValidationError・NotFoundError・StorageError)に変換し、画面には生の DB エラーを出しません。書き込みは1回の呼び出しを1つのトランザクションで完結させます。
- 金額・予算・期間などの計算は、層に依存しない純粋関数(`money.py`・`budget.py`・`period.py` など)にしています。
- 層のルールの一部は、テストで確かめています(services/ 以下が Streamlit を import しない: `tests/test_architecture.py`、API が db.py を import しない: `tests/test_api_security.py`)。
- 本番(Docker)では、FastAPI が Vue のビルド結果も配信するので、画面と API は同じポート・同じオリジンです。

## 起動方法

前提: Docker Desktop(Docker Compose v2)。

```sh
docker compose up -d --build kakeibo-web
```

ブラウザで <http://localhost:8080> を開きます(`docker compose ps` で `healthy` になれば準備完了)。
データは `./data/kakeibo.db` に保存されます。停止は `docker compose stop`、詳しくは下の「[Docker で動かす](#docker-で動かす)」を見てください。

### デモ用データで試す

本物のデータとは別の一時フォルダに、ダミーデータ(明細42件・直近3か月・全カテゴリ、全体予算とカテゴリ別予算)を入れて起動します。
前提: 手順の `.venv/bin/python` は、下の「[ローカルで動かす](#ローカルで動かす開発用)」の手順(`python3.12 -m venv .venv` → `pip install -r requirements.txt`)で作る Python 3.12 の仮想環境です。先に作っておいてください。

```sh
DEMO=$(mktemp -d)
.venv/bin/python scripts/seed_demo.py "$DEMO/kakeibo.db"
KAKEIBO_DATA_DIR="$DEMO" KAKEIBO_WEB_PORT=8090 docker compose -p kakeibo-demo up -d --build kakeibo-web
# → http://127.0.0.1:8090/

docker compose -p kakeibo-demo down   # 終わったら(デモのコンテナだけを消す)
rm -rf "$DEMO"
```

- **`KAKEIBO_DATA_DIR` を必ず指定してください**。省略すると、本物の `./data` を使います。
- `-p kakeibo-demo` で、普段のコンテナとは別のプロジェクトとして動かします(ポートも 8090 にして重ならないようにしています)。
- `seed_demo.py` は、まだないファイル・空のファイル・明細と予算が0件の DB にだけ書き込みます。データが入っている DB と、このリポジトリの `data/` の下には書き込まずにエラーで止まります。
- ダミーの明細の日付は、実行した日を含む直近3か月です(`--today YYYY-MM-DD` で基準日を変えられます)。

## テスト

```sh
source .venv/bin/activate
pytest                       # Python(サービス層・API・DB・スクリプトなど)

cd frontend
npm ci                       # 初回だけ
npm test                     # 画面(vitest)
npm run typecheck            # 型検査(vue-tsc)
```

| | 件数(2026-12-13 に実行して確認) |
|---|---|
| pytest | 756 passed |
| vitest | 179 passed(24 ファイル) |

- DB のテストは、一時ファイルかインメモリの DB だけを使います。本物の `data/kakeibo.db` は開きません(`tests/conftest.py` で DB の環境変数を消しています)。
- バックアップ・整理・デモ用データのスクリプトも、一時フォルダでテストしています(Docker の分岐は、偽の `docker` コマンドで確かめます)。
- 実際のブラウザで動かす E2E テストはまだありません(手動の確認項目は [docs/manual-test.md](docs/manual-test.md))。

## セキュリティの方針

**前提: 自分の Mac の中だけで使うアプリです。認証はありません。** インターネットや LAN に公開しないでください。

- **公開先は 127.0.0.1 だけ**: `docker-compose.yml` の `ports` で `127.0.0.1:…` に限定しています。同じ Wi-Fi の他の機器からは接続できません。
- **Host ヘッダーの制限**: API は `localhost` / `127.0.0.1` 以外の Host を 400 にします(DNS リバインディング対策)。
- **書き込みの保護**: POST・PUT・DELETE には `X-Kakeibo-Client: web` ヘッダーが必要で、Origin も確認します。CORS で許可するのは、既定では Vue の開発サーバーの Origin だけです(`*` は指定できません)。リクエストの本文は 5MB まで。
- **SQL**: すべてプレースホルダで組み立てます(文字列の連結で SQL を作りません)。
- **コンテナ**: 一般ユーザー(UID 1000)で動かし、`read_only`・`cap_drop: ALL`・`no-new-privileges` を付けています。DB はイメージに入れず、ボリュームでマウントします。
- **データを Git に入れない**: `*.db`・`data/*.db`・`backup/` を `.gitignore` と `.dockerignore` で除外しています。

詳しくは [docs/api.md](docs/api.md)・[docs/docker.md](docs/docker.md) を見てください。

## 開発の進め方

- **段階開発**: 一度に大きく作らず、段階ごとに動くものを作って確認し、タグを付けました。

  | タグ | 内容 |
  |---|---|
  | `v0.1-streamlit` | Streamlit + SQLite の最初の版 |
  | `v0.2-refactored` | 表示とロジックを分け、サービス層を導入 |
  | `v0.3-vue-readonly` | Vue 3 + TypeScript + ECharts の読み取り画面 |
  | `v0.4-vue-expenses` | 明細の一覧・検索・選択・登録・編集・削除 |
  | `v0.5-vue-complete` | 予算ダイアログ・CSV 入出力・狭い画面への対応 |
  | `v0.6-docker-web` | Vue の画面と API を1つのコンテナで配信 |
  | `v1.0-rc1` | 上をまとめたリリース候補 |

- **テストを先に書く**: 新しいロジックや不具合の修正では、先にテストを書いて失敗を確かめてから実装します。
- **本物のデータを守る**: 動作確認は、一時フォルダのテスト用 DB と、普段とは別のポート・別の Compose プロジェクトで行います。ルールは [CLAUDE.md](CLAUDE.md) にまとめています。
- **バックアップ**: 大きな変更の前に `scripts/backup.sh before-xxx` で手動のバックアップを取ります(下の「バックアップと復元」)。

コードの多くは、AI(Claude Code)が書きました。依頼文の作成や報告のレビューには、別のAI(Claude のチャット)を相談役として使いました。自分が担った役割は次のとおりです。

| 役割 | 具体例 |
| --- | --- |
| 要件・優先順位を決める | 機能の優先順(編集 > 予算 > CSV > グラフ > 見た目)、既存の家計簿サービスのような絞り込み |
| 技術を選ぶ | Vue + TypeScript、ECharts、自作CSS、Streamlit版と並行運用、ローカル限定、Docker |
| 実際に使って不具合を見つける | 削除後にチェックが残る、全角入力の金額が保存されない、など |
| AIの報告を確認する | 相談役のAIと確認項目を決め、コマンドを自分で実行して結果を判断した(テスト件数、変更してはいけないファイルの差分、実データに触れていないか) |
| 実データを守る | バックアップ、事故の復旧、安全ルールの追加 |

## 今後の課題

- **認証**: 今は認証がなく、ローカル(127.0.0.1)だけで使う前提です。他の機器から使うなら、ログインが必要です。
- **HTTPS**: 今は HTTP だけです。ローカル以外に出すなら、HTTPS(リバースプロキシなど)が必要です。
- **PostgreSQL への対応**: 今は SQLite だけです(そのため API のワーカーも1つ)。複数人で使うなら、DB の変更が必要です。
- **E2E テスト**: ブラウザを動かす自動テストがなく、ブラウザ側の挙動は手動で確認しています。
- **Streamlit 版の整理**: Vue 版と Streamlit 版の2つの画面が、同じ DB を使って並んでいます。どちらに絞るかを決める必要があります。

## バックアップと復元

本物のデータ(`./data/kakeibo.db`)のバックアップ・復元・整理の手順です。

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
