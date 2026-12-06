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
