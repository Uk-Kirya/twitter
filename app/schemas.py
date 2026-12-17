"""Контракт API. Публичные модели не содержат ключи сотрудников."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_ID = 2**31 - 1
MediaId = Annotated[int, Field(gt=0, le=MAX_ID, strict=True)]


class TweetCreate(BaseModel):
    """Текст и список ранее загруженных изображений в порядке показа."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    tweet_data: str = Field(min_length=1, max_length=280, examples=["Кто идёт на митап?"])
    tweet_media_ids: list[MediaId] = Field(default_factory=list, max_length=4, examples=[[]])

    @field_validator("tweet_data")
    @classmethod
    def validate_text(cls, value: str) -> str:
        """PostgreSQL не допускает нулевой байт в текстовых полях."""
        if "\x00" in value:
            raise ValueError("Недопустимый символ в тексте.")
        return value

    @field_validator("tweet_media_ids")
    @classmethod
    def unique_media(cls, ids: list[int]) -> list[int]:
        """Отклонить повторы, сохранив исходный порядок вложений."""
        if len(set(ids)) != len(ids):
            raise ValueError("Нельзя прикрепить один файл дважды.")
        return ids


class Success(BaseModel):
    """Подтверждение выполненной операции."""

    result: Literal[True] = True


class Error(BaseModel):
    """Единый ответ для ошибок приложения и HTTP."""

    result: Literal[False] = False
    error_type: str
    error_message: str


class TweetCreated(Success):
    """Идентификатор опубликованного твита."""

    tweet_id: int


class MediaCreated(Success):
    """Идентификатор загруженного изображения для следующей публикации."""

    media_id: int


class Person(BaseModel):
    """Автор публикации или участник подписки."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str


class Profile(Person):
    """Профиль с подписками в двух направлениях."""

    followers: list[Person]
    following: list[Person]


class UserResponse(Success):
    """Результат просмотра профиля."""

    user: Profile


class LikedBy(BaseModel):
    """Сотрудник, который отметил публикацию."""

    user_id: int
    name: str


class TweetView(BaseModel):
    """Одна запись ленты, включая время для отображения на фронтенде."""

    id: int
    content: str
    stamp: datetime
    author: Person
    likes: list[LikedBy]
    attachments: list[str]


class Feed(Success):
    """Персональная лента, упорядоченная по популярности."""

    tweets: list[TweetView]


class Health(BaseModel):
    """Доступность БД и необязательного кэша."""

    status: Literal["ok", "degraded"]
    redis: bool
