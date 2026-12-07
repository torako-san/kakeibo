# kakeibo(支出管理アプリ)

## 技術
- Python 3.12 / Streamlit / SQLite(標準のsqlite3) / pandas / pytest
- 実行: `streamlit run app.py`
- テスト: `pytest`

## 構成
- `app.py`: Streamlitの画面のみ。ロジックは書かない
- `src/kakeibo/db.py`: SQLiteのCRUD
- `src/kakeibo/analytics.py`: 集計(pandas)
- `tests/`: pytest。DBテストは一時ファイルかインメモリDBを使う
- DBファイルは `data/kakeibo.db`(Gitに入れない)

## 層の決まり
- 呼び出しの向きは `app.py` / `src/kakeibo/ui/` / `src/kakeibo/api/` → `src/kakeibo/services/` → `db.py`(と `db_ext.py`)の一方向。
  下の層から上の層を呼ばない
  - 画面(app.py・ui/)は、DB(db.py・sqlite3)を直接呼ばず、必ず services/ を通す
  - 純粋関数のモジュール(money・budget・analytics・period・csv_io・selection)は、どの層からも使ってよい
- `services/` と、それより下の層(src/kakeibo/ のうち ui/ 以外)は Streamlit を import しない
  (tests/test_architecture.py で検証している)
- `api/`(FastAPI)は services/ だけを呼び、db.py・db_ext.py・Streamlit を import しない。
  pydantic は api/ の境界(api/models.py)だけで使い、services/ には schemas.py の dataclass で渡す
  (tests/test_api_security.py で検証している)
- API のエンドポイントを追加・変更したら、docs/api.md を更新する。書き込み系には X-Kakeibo-Client ヘッダーを必須にする
- 入出力は `schemas.py` の型(frozen の dataclass)で受け渡す。dict で受け渡さない
- エラーは `errors.py` の例外で表す(ValidationError・NotFoundError・StorageError)。
  db.py などの ValueError・sqlite3.Error は services/ で変換し、画面には errors.py の例外だけが届くようにする
- 書き込み系のサービス関数は、1回の呼び出しを1つのトランザクションで完結させる
- サービス関数を追加・変更したら、docs/services.md の表を更新する
- DB 接続は `db_session.session()` で作る(DB のパスは環境変数 `KAKEIBO_DB`、未指定なら data/kakeibo.db)

## ルール
- 金額は整数(円)で扱い、floatは使わない
- SQLはプレースホルダを使う(文字列連結でSQLを組まない)
- 変更前にテストを書き、変更後に `pytest` を通す
- 一度に大きく作らず、段階ごとに止めて私に確認する
- 新しいライブラリを追加する前に確認する
EOF
## 将来の方針
- 画面はいずれVue/React + FastAPIへ移行する予定。それまではStreamlitで作る
- ロジック(検証・集計・CSV処理・予算計算など)は app.py に書かず、
  src/kakeibo/ 配下の関数にまとめる。app.py は表示と入力の受け渡しだけにする
- 新しいロジックには、必ず先にテストを書く

## テストの運用
- 不具合を直すときは、再現するテストを先に書き、失敗を確認してから直す
- st.dataframe の選択状態など、ブラウザ側の挙動は自動テストで再現できないことがある。
  その場合は、実際のブラウザで確認した結果を報告に含める
- UIを変更したあとは、docs/manual-test.md の該当項目を確認する
- 新しい機能を足したら、docs/manual-test.md に確認項目を追加する

## Docker
- ローカルのみで動かす。外部に公開しない
- ポートは必ず 127.0.0.1 に限定して公開する(例: "127.0.0.1:8501:8501")
- DBファイル(data/kakeibo.db)はイメージに入れず、ボリュームでマウントする
- .dockerignore に data/、.venv/、.git/ を入れる
- コンテナ内は一般ユーザーで動かす
- ワーカーは1つ(SQLiteのため)

## 動作確認の安全ルール(本物のデータを守る)
- 本物の `data/kakeibo.db` は、読み取り・書き込み・コピーのどれもしない(許可された場合を除く)
- テスト用のサーバーは、専用ポート(API 8010、Vite 5183、Streamlit 8511)でだけ起動する
- 8000・5173・8501(Docker の 8501 を含む)のサーバーには接続しない(利用者のサーバー)
- テスト用DBは、確認のたびに一時フォルダに新しく作り、`KAKEIBO_DB` で指定する
- ブラウザや curl で、書き込みを伴う確認をする前に、次をすべて確かめる。1つでも満たさなければ、止まって報告する
  1. 使うポートが、起動前に空いていること(lsof で確認)
  2. 自分が起動したサーバーの PID が、そのポートを持っていること
     (起動に失敗したのに、別のサーバーへ接続してしまうことを防ぐ)
  3. そのサーバーの `KAKEIBO_DB` が、一時フォルダのテスト用DBであること
- Vue の開発サーバーのプロキシ先は、環境変数 `KAKEIBO_API_URL` で変えられる(未指定なら http://127.0.0.1:8000)
