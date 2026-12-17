"""Однократное наполнение пустой базы для локальной демонстрации."""

import os
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.auth import hash_key
from app.db import SessionLocal
from app.models import Follow, Like, Tweet, User


def seed() -> None:
    """Создать демоданные одной транзакцией, не восстанавливая удалённые твиты."""
    with SessionLocal.begin() as db:
        if db.scalar(select(User.id).limit(1)) is not None:
            return

        anna = User(name="Анна Волкова", key_hash=hash_key("test"))
        lev = User(name="Лев Орлов", key_hash=hash_key("test2"))
        ira = User(name="Ирина Лебедева", key_hash=hash_key("test3"))
        db.add_all([anna, lev, ira])
        db.flush()
        db.add_all(
            [
                Follow(reader_id=anna.id, author_id=lev.id),
                Follow(reader_id=anna.id, author_id=ira.id),
                Follow(reader_id=lev.id, author_id=anna.id),
                Follow(reader_id=ira.id, author_id=lev.id),
            ]
        )

        posts = [
            (
                ira,
                "В переговорной у окна осталась синяя кружка с китом. Заберите, пока я не налила в неё чай 🐋",
            ),
            (
                lev,
                "Нашёл причину медленной ленты. На каждый твит уходило ещё два запроса в базу. Теперь на всю страницу хватает трёх.",
            ),
            (
                anna,
                "Кто завтра едет в офис на велосипеде? Могу показать короткую дорогу через парк.",
            ),
            (
                ira,
                "На пятничном показе разберём, как мы тестируем формы с клавиатуры. Начнём в 15:00, запись выложу сюда.",
            ),
            (
                lev,
                "Собираю книжную полку в кухне. Принёс «Чистую архитектуру» и сборник рассказов Брэдбери. Что ещё поставить?",
            ),
            (
                anna,
                "У нас появился клуб настолок! В четверг после работы играем в «Кодовые имена». Есть ещё два места.",
            ),
        ]
        now = datetime.now(UTC)
        tweets = [
            Tweet(author_id=user.id, content=text, stamp=now - timedelta(minutes=minutes))
            for (user, text), minutes in zip(posts, [380, 260, 117, 61, 26, 4], strict=True)
        ]
        db.add_all(tweets)
        db.flush()
        db.add_all(
            [
                Like(tweet_id=tweets[3].id, user_id=lev.id),
                Like(tweet_id=tweets[3].id, user_id=anna.id),
                Like(tweet_id=tweets[1].id, user_id=ira.id),
                Like(tweet_id=tweets[4].id, user_id=anna.id),
            ]
        )


if __name__ == "__main__" and os.getenv("SEED_DEMO", "true").lower() in {"true", "1", "yes"}:
    seed()
