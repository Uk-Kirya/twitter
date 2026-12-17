"""Ошибки API и описания ответов OpenAPI."""

import logging
from http import HTTPStatus
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException
from starlette.middleware.base import RequestResponseEndpoint

from app.schemas import Error

logger = logging.getLogger(__name__)
DESCRIPTIONS = {
    400: "Недопустимая операция или некорректная форма",
    401: "Не указан или не распознан api-key",
    403: "Нет прав на этот твит или файл",
    404: "Запрошенный объект не найден",
    409: "Изображение уже опубликовано",
    413: "Превышен допустимый размер данных",
    415: "Неподдерживаемое или повреждённое изображение",
    422: "Некорректные данные запроса",
    500: "Внутренняя ошибка сервиса",
    503: "Временно нет соединения с PostgreSQL",
}


def errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """Описать фактическое JSON-тело ошибок вместо стандартного detail."""
    return {code: {"model": Error, "description": DESCRIPTIONS[code]} for code in statuses}


def error_response(status: int, message: str) -> JSONResponse:
    """Собрать ответ без передачи клиенту внутренних подробностей исключения."""
    body = Error(error_type=HTTPStatus(status).name, error_message=message)
    return JSONResponse(status_code=status, content=body.model_dump())


def register_handlers(app: FastAPI) -> None:
    """Перехватывать ошибки приложения, маршрутизации и валидации."""

    @app.middleware("http")
    async def size_error(request: Request, call_next: RequestResponseEndpoint) -> Response:
        """Лимит тела запроса Starlette иногда возвращает 413 напрямую, минуя обработчики."""
        response = await call_next(request)
        if response.status_code == 413 and "application/json" not in response.headers.get(
            "content-type", ""
        ):
            return error_response(413, DESCRIPTIONS[413])
        return response

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException) -> JSONResponse:
        """Сохранить статус и заголовки исходной ошибки."""
        response = error_response(exc.status_code, str(exc.detail))
        if exc.headers:
            response.headers.update(exc.headers)
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_input(_: Request, exc: RequestValidationError) -> JSONResponse:
        """Указать первое неверное поле без вывода пользовательских данных."""
        issue = exc.errors()[0]
        field = ".".join(str(item) for item in issue["loc"])
        return error_response(422, f"{field}: {issue['msg']}")

    @app.exception_handler(OperationalError)
    async def database_unavailable(_: Request, exc: OperationalError) -> JSONResponse:
        """Сообщить о временной недоступности хранилища."""
        logger.error("Ошибка подключения к PostgreSQL", exc_info=exc)
        return error_response(503, DESCRIPTIONS[503])

    @app.exception_handler(Exception)
    async def unexpected(_: Request, exc: Exception) -> JSONResponse:
        """Оставить технические детали в журнале сервера."""
        logger.error("Внутренняя ошибка API", exc_info=exc)
        return error_response(500, DESCRIPTIONS[500])
