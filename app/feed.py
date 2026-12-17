"""Чтение ленты и согласование версий кэша с транзакциями PostgreSQL."""

import logging
import os
from uuid import uuid4

from pydantic import ValidationError
from redis import Redis, RedisError
from redis.backoff import NoBackoff
from redis.retry import Retry
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import Follow, Like, Media, Tweet, User
from app.schemas import Feed, LikedBy, Person, TweetView

logger = logging.getLogger(__name__)
cache = Redis.from_url(
    os.getenv("REDIS_URL", "redis://redis:6379/0"),
    socket_timeout=0.3,
    socket_connect_timeout=0.3,
    retry=Retry(NoBackoff(), 0),
)
CACHE_SECONDS = 60


def invalidate_readers(db: Session, author_id: int) -> None:
    """Сменить ключи лент автора и читателей в той же транзакции, что и запись."""
    readers = select(Follow.reader_id).where(Follow.author_id == author_id)
    db.execute(
        update(User)
        .where(or_(User.id == author_id, User.id.in_(readers)))
        .values(feed_version=uuid4())
        .execution_options(synchronize_session=False)
    )


def load_feed(db: Session, user_id: int, page: int, limit: int | None) -> Feed:
    """Отобрать записи в SQL, получить авторов, лайки и ссылки без запросов в цикле."""
    authors = select(Follow.author_id).where(Follow.reader_id == user_id)
    popularity = select(func.count()).where(Like.tweet_id == Tweet.id).scalar_subquery()
    statement = (
        select(Tweet)
        .where(or_(Tweet.author_id == user_id, Tweet.author_id.in_(authors)))
        .order_by(popularity.desc(), Tweet.stamp.desc(), Tweet.id.desc())
        .options(
            joinedload(Tweet.author).load_only(User.id, User.name),
            selectinload(Tweet.liked_by).load_only(User.id, User.name),
            selectinload(Tweet.media).load_only(Media.public_id),
        )
    )
    if limit is not None:
        statement = statement.offset((page - 1) * limit).limit(limit)
    return Feed(
        tweets=[
            TweetView(
                id=tweet.id,
                content=tweet.content,
                stamp=tweet.stamp,
                author=Person.model_validate(tweet.author),
                likes=[LikedBy(user_id=user.id, name=user.name) for user in tweet.liked_by],
                attachments=[f"/media/{item.public_id}" for item in tweet.media],
            )
            for tweet in db.scalars(statement)
        ]
    )


def get_feed(db: Session, user: User, page: int, limit: int | None) -> Feed:
    """При сбое Redis или несовместимой записи вернуть свежую ленту из БД."""
    key = f"feed:{user.id}:{user.feed_version}:{page}:{limit}"
    try:
        cached = cache.get(key)
        if isinstance(cached, bytes):
            return Feed.model_validate_json(cached)
    except RedisError:
        logger.warning("Чтение Redis недоступно, запрашиваем ленту из PostgreSQL")
        return load_feed(db, user.id, page, limit)
    except ValidationError:
        logger.warning("Обновляем устаревший формат кэша ленты")

    feed = load_feed(db, user.id, page, limit)
    try:
        cache.setex(key, CACHE_SECONDS, feed.model_dump_json())
    except RedisError:
        logger.warning("Не удалось записать ленту в Redis")
    return feed
