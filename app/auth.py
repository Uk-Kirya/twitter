"""Идентификация пользователя по заголовку корпоративного клиента."""

from hashlib import sha256
from typing import Annotated

from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader
from sqlalchemy import select

from app.db import Database
from app.models import User

key_header = APIKeyHeader(
    name="api-key", auto_error=False, description="Демоключи: test, test2, test3"
)


def hash_key(key: str) -> str:
    """Вычислить отпечаток ключа для поиска по индексу."""
    return sha256(key.encode()).hexdigest()


def current_user(db: Database, key: Annotated[str | None, Security(key_header)]) -> User:
    """Проверить ключ и вернуть сотрудника для текущего запроса."""
    user = db.scalar(select(User).where(User.key_hash == hash_key(key))) if key else None
    if user is None:
        raise HTTPException(401, "Укажите действующий ключ в заголовке api-key.")
    return user


Viewer = Annotated[User, Security(current_user)]
