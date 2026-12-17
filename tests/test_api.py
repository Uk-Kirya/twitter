"""Контракт API с реальными PostgreSQL и Redis."""

from datetime import datetime
from io import BytesIO
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
from PIL import Image

ME = {"api-key": "test"}
OTHER = {"api-key": "test2"}


def check(response: Response, status: int = 200) -> dict[str, Any]:
    """Проверить HTTP-статус и общий формат ответа."""
    assert response.status_code == status, response.text
    data: dict[str, Any] = response.json()
    assert data["result"] is (status == 200)
    if status != 200:
        assert set(data) == {"result", "error_type", "error_message"}
        for field in ("error_type", "error_message"):
            assert isinstance(data[field], str) and data[field]
    return data


def feed(client: TestClient) -> list[dict[str, Any]]:
    """Прочитать всю ленту первого пользователя."""
    tweets: list[dict[str, Any]] = check(client.get("/api/tweets", headers=ME))["tweets"]
    return tweets


def publish(client: TestClient, text: str, *, key: str = "test") -> int:
    """Опубликовать твит без вложений."""
    response = client.post("/api/tweets", headers={"api-key": key}, json={"tweet_data": text})
    tweet_id = check(response)["tweet_id"]
    assert isinstance(tweet_id, int)
    return tweet_id


def upload(client: TestClient, color: str) -> tuple[int, bytes]:
    """Загрузить маленький PNG и вернуть его идентификатор и исходные байты."""
    buffer = BytesIO()
    Image.new("RGB", (2, 2), color).save(buffer, format="PNG")
    png = buffer.getvalue()
    files = {"file": ("img.png", png, "image/png")}
    media_id = check(client.post("/api/medias", headers=ME, files=files))["media_id"]
    assert isinstance(media_id, int)
    return media_id, png


def test_api_key(client: TestClient) -> None:
    """Анонимный и неизвестный пользователь не получают данные."""
    check(client.get("/api/users/me"), 401)
    check(client.get("/api/tweets", headers={"api-key": "unknown"}), 401)
    check(client.post("/api/tweets", json={"tweet_data": "Привет"}), 401)


def test_follow_and_feed(client: TestClient) -> None:
    """Подписка меняет обе стороны связи и состав ленты без дублей."""
    own = publish(client, "Свой твит")
    other = publish(client, "Твит коллеги", key="test2")
    assert {own, other} <= {item["id"] for item in feed(client)}
    me = check(client.get("/api/users/me", headers=ME))["user"]
    assert me == check(client.get("/api/users/1", headers=OTHER))["user"]
    assert set(me) == {"id", "name", "followers", "following"}
    assert me["id"] == 1
    for method, subscribed in [("DELETE", False), ("POST", True)]:
        for _ in range(2):
            assert check(client.request(method, "/api/users/2/follow", headers=ME)) == {
                "result": True
            }
        mine = check(client.get("/api/users/me", headers=ME))["user"]
        theirs = check(client.get("/api/users/2", headers=ME))["user"]
        assert mine["following"].count({"id": 2, "name": theirs["name"]}) == int(subscribed)
        assert theirs["followers"].count({"id": 1, "name": me["name"]}) == int(subscribed)
        assert mine["followers"] == me["followers"]
        visible = {item["id"] for item in feed(client)}
        assert own in visible
        assert (other in visible) is subscribed


def test_likes_and_ranking(client: TestClient) -> None:
    """По популярности старый твит обгоняет новый, после снятия лайков уступает."""
    first = publish(client, "Вчера")
    second = publish(client, "Сегодня")
    path = f"/api/tweets/{first}/likes"
    for _ in range(2):
        assert check(client.post(path, headers=OTHER)) == {"result": True}
    profile = check(client.get("/api/users/me", headers=OTHER))["user"]
    ranked = feed(client)
    counts = [len(item["likes"]) for item in ranked]
    assert counts == sorted(counts, reverse=True)
    older, newer = [item for item in ranked if item["id"] in (first, second)]
    assert older["id"] == first and newer["id"] == second
    assert older["likes"] == [{"user_id": 2, "name": profile["name"]}]
    for _ in range(2):
        assert check(client.delete(path, headers=OTHER)) == {"result": True}
    newer, older = [item for item in feed(client) if item["id"] in (first, second)]
    assert newer["id"] == second and older["id"] == first
    assert older["likes"] == []


def test_pagination(client: TestClient) -> None:
    """Фронтенд передаёт в offset номер страницы с единицы."""
    tweets = feed(client)
    assert len(tweets) > 5
    for page in (1, 2, len(tweets) + 1):
        params = {"offset": page, "limit": 5}
        data = check(client.get("/api/tweets", headers=ME, params=params))
        assert data["tweets"] == tweets[(page - 1) * 5 : page * 5]


def test_attachments_and_deletion(client: TestClient) -> None:
    """Вложения сохраняют порядок, защищены от повторного использования и удаляются."""
    red_id, red = upload(client, "red")
    blue_id, blue = upload(client, "blue")
    body = {"tweet_data": "Цвета", "tweet_media_ids": [blue_id, red_id]}
    check(client.post("/api/tweets", headers=OTHER, json=body), 403)
    tweet_id = check(client.post("/api/tweets", headers=ME, json=body))["tweet_id"]
    check(client.post("/api/tweets", headers=ME, json=body), 409)
    path = f"/api/tweets/{tweet_id}"
    check(client.delete(path, headers=OTHER), 403)
    tweet = next(item for item in feed(client) if item["id"] == tweet_id)
    assert tweet["content"] == "Цвета"
    assert tweet["author"]["id"] == 1 and tweet["author"]["name"]
    assert datetime.fromisoformat(tweet["stamp"]).tzinfo is not None
    for url, expected in zip(tweet["attachments"], (blue, red), strict=True):
        image = client.get(url)
        assert image.status_code == 200
        assert image.headers["content-type"] == "image/png"
        assert image.content == expected

    check(client.post(f"{path}/likes", headers=OTHER))
    assert check(client.delete(path, headers=ME)) == {"result": True}
    assert tweet_id not in {item["id"] for item in feed(client)}
    check(client.delete(path, headers=ME), 404)
    for url in tweet["attachments"]:
        check(client.get(url), 404)


def test_invalid_upload(client: TestClient) -> None:
    """Одного расширения и заявленного MIME-типа недостаточно."""
    files = {"file": ("image.png", b"not a PNG", "image/png")}
    check(client.post("/api/medias", headers=ME, files=files), 415)
    check(client.post("/api/medias", headers=ME), 422)


def test_validation(client: TestClient) -> None:
    """Отклонённые запросы не оставляют в ленте частично созданных твитов."""
    initial = feed(client)
    for body in ({}, {"tweet_data": "   "}, {"tweet_data": "Фото", "tweet_media_ids": [-1]}):
        check(client.post("/api/tweets", headers=ME, json=body), 422)
    missing = {"tweet_data": "Фото", "tweet_media_ids": [999999]}
    check(client.post("/api/tweets", headers=ME, json=missing), 404)
    check(client.get("/api/tweets?limit=0", headers=ME), 422)
    assert feed(client) == initial


@pytest.mark.parametrize(
    ("method", "path", "status"),
    [
        ("POST", "/api/users/1/follow", 400),
        ("POST", "/api/users/999999/follow", 404),
        ("GET", "/api/users/999999", 404),
        ("GET", "/api/users/invalid", 422),
        ("POST", "/api/tweets/999999/likes", 404),
        ("DELETE", "/api/tweets/999999/likes", 404),
    ],
)
def test_errors(client: TestClient, method: str, path: str, status: int) -> None:
    """Ошибки предметной области и маршрутизации имеют единый формат."""
    check(client.request(method, path, headers=ME), status)


def test_swagger(client: TestClient) -> None:
    """Swagger доступен без ключа и описывает успешные ответы и ошибки API."""
    assert client.get("/docs").status_code == 200
    paths = client.get("/openapi.json").json()["paths"]
    assert "/api/tweets" in paths and "/api/medias" in paths
    for path, methods in paths.items():
        if path.startswith("/api/"):
            for operation in methods.values():
                for code in ("200", "401"):
                    assert "application/json" in operation["responses"][code]["content"]


def test_body_limit(client: TestClient) -> None:
    """Даже при раннем отказе Starlette ответ должен остаться в формате API."""
    files = {"file": ("big.png", b"0" * (6 * 1024 * 1024), "image/png")}
    check(client.post("/api/medias", headers=ME, files=files), 413)
    check(client.post("/api/tweets", headers=ME, json={"tweet_data": "z" * 66000}), 413)


def test_frontend_and_health(client: TestClient) -> None:
    """Vue-маршруты и файлы доступны напрямую, неизвестные URL API возвращают JSON."""
    for path in ("/", "/login", "/profile/2"):
        page = client.get(path)
        assert page.status_code == 200 and 'id="app"' in page.text
    assert client.get("/favicon.ico").status_code == 200
    assert client.get("/health").json() == {"status": "ok", "redis": True}
    check(client.get("/api/unknown", headers=ME), 404)
    check(client.put("/api/tweets", headers=ME), 405)


def test_cached_feed(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Повторное чтение попадает в Redis, публикация меняет ленты подписчиков."""
    from unittest.mock import Mock

    import app.feed as service

    original = feed(client)
    calls = Mock(wraps=service.load_feed)
    monkeypatch.setattr(service, "load_feed", calls)
    assert feed(client) == original
    calls.assert_not_called()
    tweet_id = publish(client, "Новый твит", key="test2")
    assert tweet_id in {tweet["id"] for tweet in feed(client)}
    calls.assert_called_once()


def test_seed_on_restart(client: TestClient) -> None:
    """Повторный запуск не восстанавливает удалённые демотвиты."""
    from app.seed import seed

    previous = feed(client)
    own = next(item for item in previous if item["author"]["id"] == 1)
    check(client.delete(f"/api/tweets/{own['id']}", headers=ME))
    seed()
    assert feed(client) == [item for item in previous if item != own]
