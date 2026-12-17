"""Проверки правил публикации, изображений и кэша без внешних сервисов."""

from io import BytesIO
from unittest.mock import Mock, patch
from uuid import uuid4

import pytest
from fastapi import HTTPException
from PIL import Image
from pydantic import ValidationError
from redis import RedisError

from app import feed, images
from app.models import User
from app.schemas import Feed, TweetCreate


def test_normalization() -> None:
    """Убрать пробелы по краям, сохранить переносы строк и порядок фотографий."""
    data = TweetCreate(tweet_data="  Кофе?\nЧерез пять минут. ", tweet_media_ids=[3, 1])
    assert data.tweet_data == "Кофе?\nЧерез пять минут."
    assert data.tweet_media_ids == [3, 1]
    assert TweetCreate(tweet_data="я" * 280).tweet_media_ids == []


@pytest.mark.parametrize("text", ["", " \n ", "x" * 281, "абв\x00где"])
def test_invalid_text(text: str) -> None:
    """Отклонить пустую строку, нулевой байт и превышение длины."""
    with pytest.raises(ValidationError):
        TweetCreate(tweet_data=text)


@pytest.mark.parametrize("ids", [[1, 1], [1, 2, 3, 4, 5], [-1], [2**31], [True], ["1"]])
def test_invalid_media_ids(ids: list[object]) -> None:
    """Для вложений нужны уникальные положительные числовые идентификаторы."""
    with pytest.raises(ValidationError):
        TweetCreate.model_validate({"tweet_data": "Фото", "tweet_media_ids": ids})


def sample(format_name: str) -> bytes:
    """Создать небольшое изображение известного формата в памяти."""
    buffer = BytesIO()
    Image.new("RGB", (4, 3), "orange").save(buffer, format=format_name)
    return buffer.getvalue()


@pytest.mark.parametrize("format_name", ["JPEG", "GIF", "PNG", "WEBP"])
def test_image_type(format_name: str) -> None:
    """MIME выводится из декодированного файла."""
    assert images.validate_image(sample(format_name)) == f"image/{format_name.lower()}"


def test_size_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    """Размер файла и число пикселей ограничены независимо друг от друга."""
    with pytest.raises(HTTPException) as error:
        images.validate_image(b"x" * (images.MAX_FILE_SIZE + 1))
    assert error.value.status_code == 413
    monkeypatch.setattr(images, "MAX_PIXELS", 10)
    with pytest.raises(HTTPException) as error:
        images.validate_image(sample("PNG"))
    assert error.value.status_code == 413


@pytest.mark.parametrize("data", [b"", b"<svg></svg>", sample("PNG")[:32]])
def test_broken_image(data: bytes) -> None:
    """Не сохранять пустые, повреждённые или неподдерживаемые файлы."""
    with pytest.raises(HTTPException) as error:
        images.validate_image(data)
    assert error.value.status_code == 415


@pytest.mark.parametrize("failure", ["read", "write", "invalid"])
def test_cache_fallback(failure: str) -> None:
    """Сбой чтения, записи или повреждение кэша не прерывают запрос ленты."""
    viewer = User(id=17, feed_version=uuid4())
    db = Mock()
    expected = Feed(tweets=[])
    with (
        patch.object(feed, "cache") as cache,
        patch.object(feed, "load_feed", return_value=expected) as load,
    ):
        cache.get.return_value = None
        if failure == "read":
            cache.get.side_effect = RedisError()
        elif failure == "write":
            cache.setex.side_effect = RedisError()
        else:
            cache.get.return_value = b"invalid"
        assert feed.get_feed(db, viewer, 2, 5) == expected
        load.assert_called_once_with(db, 17, 2, 5)
