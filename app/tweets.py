"""Публикации, вложения, лента и лайки."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, UploadFile
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.auth import Viewer
from app.db import Database
from app.errors import errors
from app.feed import get_feed, invalidate_readers
from app.images import MAX_FILE_SIZE, validate_image
from app.models import Like, Media, Tweet
from app.schemas import MAX_ID, Feed, MediaCreated, Success, TweetCreate, TweetCreated

router = APIRouter(tags=["Твиты"])
TweetId = Annotated[int, Path(gt=0, le=MAX_ID, description="Идентификатор твита")]


@router.get("/tweets", summary="Персональная лента")
def timeline(
    db: Database,
    user: Viewer,
    offset: Annotated[int, Query(ge=1, le=MAX_ID, description="Номер страницы с единицы")] = 1,
    limit: Annotated[int | None, Query(ge=1, le=100, description="Размер страницы")] = None,
) -> Feed:
    """Свои твиты и подписки по убыванию лайков, затем от новых к старым.
    Без limit возвращается вся лента.
    """
    return get_feed(db, user, offset, limit)


@router.post(
    "/medias",
    summary="Загрузить изображение",
    responses=errors(400, 413, 415),
    max_body_size=MAX_FILE_SIZE + 65536,
    form_limits={"max_files": 1},
)
def upload(file: UploadFile, db: Database, user: Viewer) -> MediaCreated:
    """Передайте в поле file один JPEG, PNG, GIF или WebP до 5 МиБ и 16 Мп."""
    data = file.file.read(MAX_FILE_SIZE + 1)
    media = Media(data=data, mime_type=validate_image(data), owner_id=user.id)
    db.add(media)
    db.commit()
    return MediaCreated(media_id=media.id)


def lock_media(db: Session, ids: list[int], owner_id: int) -> list[Media]:
    """Заблокировать вложения в порядке id и вернуть в порядке из запроса."""
    if not ids:
        return []
    query = select(Media).where(Media.id.in_(ids)).order_by(Media.id).with_for_update()
    items = {media.id: media for media in db.scalars(query)}
    if len(items) != len(ids):
        raise HTTPException(404, "Изображение не найдено.")
    if any(item.owner_id != owner_id for item in items.values()):
        raise HTTPException(403, "Можно прикреплять только свои изображения.")
    if any(item.tweet_id is not None for item in items.values()):
        raise HTTPException(409, "Изображение уже прикреплено к твиту.")
    return [items[media_id] for media_id in ids]


@router.post(
    "/tweets",
    summary="Опубликовать твит",
    responses=errors(400, 403, 404, 409, 413),
    max_body_size=65536,
)
def publish(body: TweetCreate, db: Database, user: Viewer) -> TweetCreated:
    """Создать твит с текстом до 280 символов и максимум четырьмя изображениями."""
    attachments = lock_media(db, body.tweet_media_ids, user.id)
    tweet = Tweet(content=body.tweet_data, author_id=user.id)
    db.add(tweet)
    db.flush()
    for position, media in enumerate(attachments):
        media.tweet_id = tweet.id
        media.position = position
    invalidate_readers(db, user.id)
    db.commit()
    return TweetCreated(tweet_id=tweet.id)


def lock_tweet(db: Session, tweet_id: int) -> Tweet:
    """Не допустить одновременного удаления твита при изменении лайков."""
    tweet = db.get(Tweet, tweet_id, with_for_update=True)
    if tweet is None:
        raise HTTPException(404, "Твит не найден.")
    return tweet


@router.delete("/tweets/{tweet_id}", summary="Удалить свой твит", responses=errors(403, 404))
def remove(tweet_id: TweetId, db: Database, user: Viewer) -> Success:
    """Вместе с твитом база удалит лайки и вложения."""
    tweet = lock_tweet(db, tweet_id)
    if tweet.author_id != user.id:
        raise HTTPException(403, "Удалить твит может только автор.")
    db.delete(tweet)
    invalidate_readers(db, user.id)
    db.commit()
    return Success()


@router.post("/tweets/{tweet_id}/likes", summary="Поставить лайк", responses=errors(404))
def like(tweet_id: TweetId, db: Database, user: Viewer) -> Success:
    """Отметить твит без повторного увеличения счётчика."""
    tweet = lock_tweet(db, tweet_id)
    db.execute(insert(Like).values(tweet_id=tweet_id, user_id=user.id).on_conflict_do_nothing())
    invalidate_readers(db, tweet.author_id)
    db.commit()
    return Success()


@router.delete("/tweets/{tweet_id}/likes", summary="Убрать лайк", responses=errors(404))
def unlike(tweet_id: TweetId, db: Database, user: Viewer) -> Success:
    """Снять только собственную отметку."""
    tweet = lock_tweet(db, tweet_id)
    db.execute(delete(Like).where(Like.tweet_id == tweet_id, Like.user_id == user.id))
    invalidate_readers(db, tweet.author_id)
    db.commit()
    return Success()
