"""Uniform error envelope handling.

Every failure leaves the API as ``{"error": {"code", "message", "fields"}}``
with no traceback, DSN or form contents.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("app.errors")


class ApiError(Exception):
    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        fields: dict[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self.code = code
        self.message = message
        self.fields = fields or {}
        super().__init__(message)


def error_response(status_code: int, code: str, message: str, fields: dict[str, str] | None = None) -> JSONResponse:
    body: dict[str, Any] = {"error": {"code": code, "message": message, "fields": fields or {}}}
    return JSONResponse(status_code=status_code, content=body)


def _field_name(location: list[Any]) -> str:
    parts = [str(item) for item in location if item not in ("body", "query", "path")]
    return ".".join(parts) or "request"


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_request: Request, exc: ApiError) -> JSONResponse:
        return error_response(exc.status_code, exc.code, exc.message, exc.fields)

    @app.exception_handler(RequestValidationError)
    async def _validation(_request: Request, exc: RequestValidationError) -> JSONResponse:
        fields: dict[str, str] = {}
        for item in exc.errors():
            if item.get("type") == "json_invalid":
                # loc 形如 ("body", 字符偏移)，偏移量对前端没有意义，统一归到 request
                fields.setdefault("request", "请求体不是合法的 JSON")
                continue
            name = _field_name(list(item.get("loc", [])))
            fields.setdefault(name, item.get("msg", "校验失败"))
        return error_response(422, "VALIDATION_ERROR", "请求参数不合法", fields)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED", 413: "PAYLOAD_TOO_LARGE"}.get(
            exc.status_code, "HTTP_ERROR"
        )
        message = str(exc.detail) if exc.detail else "请求无法处理"
        return error_response(exc.status_code, code, message)

    @app.exception_handler(SQLAlchemyError)
    async def _db(_request: Request, exc: SQLAlchemyError) -> JSONResponse:
        logger.warning("database failure: %s", type(exc).__name__)
        return error_response(503, "SERVICE_UNAVAILABLE", "数据库暂时不可用，请稍后重试")

    @app.exception_handler(Exception)
    async def _unhandled(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error: %s", type(exc).__name__)
        return error_response(500, "INTERNAL_ERROR", "服务器内部错误")
