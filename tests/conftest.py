"""Подготовка изолированных хранилищ для интеграционных тестов."""

import os
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import make_url

TEST_URL = os.getenv("TEST_DATABASE_URL")
if TEST_URL:
    # Конфигурация приложения читается при первом импорте, ещё на этапе сбора тестов.
    os.environ["DATABASE_URL"] = TEST_URL


@pytest.fixture
def client() -> Iterator[TestClient]:
    """Начинать каждый сценарий с одних и тех же демонстрационных данных."""
    if not TEST_URL:
        pytest.skip("Для интеграционных тестов задайте TEST_DATABASE_URL")
    if make_url(TEST_URL).database != "twitter_test":
        pytest.fail("Для тестов разрешена только база twitter_test")

    from app.db import engine
    from app.main import app
    from app.models import Base
    from app.seed import seed

    with engine.begin() as connection:
        current_db = connection.exec_driver_sql("SELECT current_database()").scalar_one()
        if current_db != "twitter_test":
            pytest.fail("Приложение подключено не к twitter_test")
        quote = engine.dialect.identifier_preparer.format_table
        tables = ", ".join(quote(table) for table in Base.metadata.sorted_tables)
        connection.exec_driver_sql(f"TRUNCATE {tables} RESTART IDENTITY")
    seed()
    with TestClient(app) as session:
        yield session
