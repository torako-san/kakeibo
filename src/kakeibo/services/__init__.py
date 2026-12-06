"""サービス層。画面(Streamlit)や将来の API から呼ぶ。Streamlit には依存しない。

各関数は、呼び出し側が db_session.session() で開いた接続を受け取る。
戻り値は kakeibo.schemas の型、エラーは kakeibo.errors の例外。
集計・判定のロジックは db.py・analytics.py・budget.py にあり、ここでは組み合わせるだけ。
"""
