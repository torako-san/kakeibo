"""テスト全体の共通設定。"""
import pytest

from kakeibo import config


@pytest.fixture(autouse=True)
def _isolate_db_env(monkeypatch):
    """開発者の環境変数で、テストが実際の DB(data/kakeibo.db など)を開いたり、設定が変わったりしないようにする。

    DB のパスが必要なテストは、各自のフィクスチャで環境変数を設定する。
    """
    monkeypatch.delenv(config.DB_ENV, raising=False)
    monkeypatch.delenv(config.LEGACY_DB_ENV, raising=False)
    monkeypatch.delenv(config.CORS_ENV, raising=False)
    monkeypatch.delenv(config.WEB_DIST_ENV, raising=False)
    monkeypatch.delenv(config.WEB_ORIGINS_ENV, raising=False)
