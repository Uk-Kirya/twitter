"""Подключение к PostgreSQL и сессия на один запрос."""

import os
from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session, sessionmaker

database_url = os.getenv("DATABASE_URL") or URL.create(
    "postgresql+psycopg",
    username="twitter",
    password=os.getenv("POSTGRES_PASSWORD", "twitter_local"),
    host="db",
    database="twitter",
)
engine = create_engine(database_url, pool_pre_ping=True, hide_parameters=True)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    """Закрыть сессию и откатить незавершённую транзакцию после запроса."""
    with SessionLocal() as db:
        yield db


Database = Annotated[Session, Depends(get_db)]
