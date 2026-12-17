"""Точка входа сервиса и раздача собранного Vue-клиента."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi_offline import FastAPIOffline
from redis import RedisError
from sqlalchemy import select

from app import tweets, users
from app.db import Database, engine
from app.errors import errors, register_handlers
from app.feed import cache
from app.images import IMAGE_TYPES
from app.models import Media
from app.schemas import Health

DIST = Path(__file__).resolve().parents[1] / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Освободить соединения при остановке приложения."""
    yield
    cache.close()
    engine.dispose()


app = FastAPIOffline(
    title="Корпоративный микроблог",
    description="Для работы с /api нажмите **Authorize** и введите один из ключей "
    "`test`, `test2` или `test3`. Регистрация не требуется.",
    version="1.0.0",
    lifespan=lifespan,
    responses=errors(500, 503),
    swagger_ui_parameters={"validatorUrl": None},
)
register_handlers(app)
for router in (tweets.router, users.router):
    app.include_router(router, prefix="/api", responses=errors(401, 422))


@app.get(
    "/media/{public_id}",
    tags=["Вложения"],
    summary="Открыть опубликованное изображение",
    response_class=Response,
    responses={
        **errors(404, 422),
        200: {
            "description": "Исходное изображение",
            "content": {
                mime: {"schema": {"type": "string", "format": "binary"}}
                for mime in IMAGE_TYPES.values()
            },
        },
    },
)
def image(public_id: UUID, db: Database) -> Response:
    """Ссылка из attachments открывается в браузере без заголовка api-key."""
    row = db.execute(
        select(Media.data, Media.mime_type).where(
            Media.public_id == public_id, Media.tweet_id.is_not(None)
        )
    ).one_or_none()
    if row is None:
        raise HTTPException(404, "Изображение не найдено.")
    return Response(
        content=row.data,
        media_type=row.mime_type,
        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, no-store"},
    )


@app.get("/health", tags=["Сервис"], summary="Готовность сервиса")
def health(db: Database) -> Health:
    """При сбое кэша лента продолжает работать через PostgreSQL."""
    db.execute(select(1))
    try:
        available = bool(cache.ping())
    except RedisError:
        available = False
    return Health(status="ok" if available else "degraded", redis=available)


@app.get("/", include_in_schema=False)
@app.get("/login", include_in_schema=False)
@app.get("/profile/{profile_id:int}", include_in_schema=False)
def frontend() -> FileResponse:
    """Вернуть точку входа для маршрутов Vue Router."""
    return FileResponse(DIST / "index.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    """Отдать иконку из поставки фронтенда."""
    return FileResponse(DIST / "favicon.ico")


app.mount("/js", StaticFiles(directory=DIST / "js"), name="js")
app.mount("/css", StaticFiles(directory=DIST / "css"), name="css")
