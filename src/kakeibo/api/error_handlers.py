"""例外を、決まった形の JSON の応答にする。

- ValidationError・入力の型の誤り → 422 {"message": ..., "errors": {項目名: 理由}}
- NotFoundError → 404 {"message": ...}
- StorageError・想定外の例外 → 500 {"message": ...}。詳細(スタックトレース・パス・SQL)はログにだけ出す
"""
import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from kakeibo.errors import NotFoundError, StorageError, ValidationError

logger = logging.getLogger("kakeibo.api")

VALIDATION_MESSAGE = "入力内容を確認してください"
STORAGE_MESSAGE = "データベースの処理に失敗しました。変更は保存されていません。"
INTERNAL_MESSAGE = "サーバーでエラーが発生しました"
RESOURCE_NAMES = {"expense": "支出", "category": "カテゴリ"}
HTTP_MESSAGES = {
    404: "見つかりません",
    405: "このメソッドは使えません",
}


def error_response(status: int, message: str, errors: dict[str, str] | None = None) -> JSONResponse:
    body: dict = {"message": message}
    if errors is not None:
        body["errors"] = errors
    return JSONResponse(status_code=status, content=body)


# ---- 入力の型の誤り(pydantic)を、項目名と日本語の理由にする ----

def _field_name(error: dict) -> str:
    """("body", "categories", "7") → "categories.7"。辞書のキーの誤りを示す "[key]" は省く。"""
    loc = [str(p) for p in error.get("loc", ()) if p != "[key]"]
    if error.get("type") == "json_invalid" or len(loc) <= 1:
        return "body" if not loc or loc[0] == "body" else loc[0]
    return ".".join(loc[1:])


def _reason(error: dict) -> str:
    kind = error.get("type", "")
    ctx = error.get("ctx") or {}
    messages = {
        "missing": "必須の項目です",
        "extra_forbidden": "不明な項目です",
        "int_type": "整数で指定してください",
        "int_parsing": "整数で指定してください",
        "string_type": "文字列で指定してください",
        "bool_parsing": "true か false で指定してください",
        "bool_type": "true か false で指定してください",
        "list_type": "配列で指定してください",
        "dict_type": "オブジェクトで指定してください",
        "model_attributes_type": "オブジェクトで指定してください",
        "json_invalid": "JSON の形式が正しくありません",
        "string_pattern_mismatch": "形式が正しくありません",
    }
    if kind in messages:
        return messages[kind]
    if kind == "greater_than_equal":
        return f"{ctx.get('ge')} 以上で指定してください"
    if kind == "less_than_equal":
        return f"{ctx.get('le')} 以下で指定してください"
    if kind == "too_long":
        return f"{ctx.get('max_length')} 件以下で指定してください"
    if kind == "literal_error":
        return f"{ctx.get('expected')} のいずれかで指定してください"
    if kind == "value_error":  # 自前の検証(models.py)の文言
        return str(ctx.get("error") or error.get("msg", ""))
    return "値が正しくありません"


def validation_errors(errors: list[dict]) -> dict[str, str]:
    result: dict[str, str] = {}
    for error in errors:
        result.setdefault(_field_name(error), _reason(error))
    return result


# ---- 登録 ----

def install(app: FastAPI) -> None:
    @app.exception_handler(ValidationError)
    def _validation(request: Request, exc: ValidationError) -> JSONResponse:
        return error_response(422, VALIDATION_MESSAGE, exc.errors)

    @app.exception_handler(RequestValidationError)
    def _request_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(422, VALIDATION_MESSAGE, validation_errors(list(exc.errors())))

    @app.exception_handler(NotFoundError)
    def _not_found(request: Request, exc: NotFoundError) -> JSONResponse:
        return error_response(404, f"{RESOURCE_NAMES.get(exc.resource, '対象')}が見つかりません")

    @app.exception_handler(StorageError)
    def _storage(request: Request, exc: StorageError) -> JSONResponse:
        logger.error("DB の処理に失敗しました: %s %s", request.method, request.url.path,
                     exc_info=exc)
        return error_response(500, STORAGE_MESSAGE)

    @app.exception_handler(StarletteHTTPException)
    def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        # FastAPI・Starlette 自身が出す 404(パスがない)・405 など。detail は英語なので置き換える
        message = HTTP_MESSAGES.get(exc.status_code) or (
            exc.detail if isinstance(exc.detail, str) else "エラーが発生しました"
        )
        return JSONResponse(status_code=exc.status_code, content={"message": message},
                            headers=getattr(exc, "headers", None))

    @app.exception_handler(Exception)
    def _internal(request: Request, exc: Exception) -> JSONResponse:
        # 例外のメッセージには、パスや SQL が含まれうるので返さない
        logger.error("想定外のエラー: %s %s", request.method, request.url.path, exc_info=exc)
        return error_response(500, INTERNAL_MESSAGE)
