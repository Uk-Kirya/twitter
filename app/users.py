"""Профили и управление подписками."""

from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Path
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.auth import Viewer
from app.db import Database
from app.errors import errors
from app.models import Follow, User
from app.schemas import MAX_ID, Person, Profile, Success, UserResponse

router = APIRouter(prefix="/users", tags=["Сотрудники"])
UserId = Annotated[int, Path(gt=0, le=MAX_ID, description="Идентификатор сотрудника")]


def require_user(db: Session, user_id: int) -> User:
    """Найти профиль или вернуть контролируемую ошибку."""
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "Сотрудник не найден.")
    return user


def profile(db: Session, user: User) -> UserResponse:
    """Прочитать обе стороны подписки без рекурсивных списков пользователей."""
    people = select(User.id, User.name).order_by(User.id)
    followers = people.join(Follow, User.id == Follow.reader_id).where(Follow.author_id == user.id)
    following = people.join(Follow, User.id == Follow.author_id).where(Follow.reader_id == user.id)
    return UserResponse(
        user=Profile(
            id=user.id,
            name=user.name,
            followers=[Person.model_validate(row) for row in db.execute(followers)],
            following=[Person.model_validate(row) for row in db.execute(following)],
        )
    )


@router.get("/me", summary="Свой профиль")
def me(db: Database, user: Viewer) -> UserResponse:
    """Получить имя, подписчиков и подписки владельца ключа."""
    return profile(db, user)


@router.get("/{user_id}", summary="Профиль сотрудника", responses=errors(404))
def get_user(user_id: UserId, db: Database, user: Viewer) -> UserResponse:
    """Посмотреть профиль по числовому идентификатору."""
    return profile(db, require_user(db, user_id))


@router.post("/{user_id}/follow", summary="Подписаться", responses=errors(400, 404))
def follow(user_id: UserId, db: Database, user: Viewer) -> Success:
    """Повторная подписка не создаёт дубликат."""
    if user_id == user.id:
        raise HTTPException(400, "Нельзя подписаться на себя.")
    require_user(db, user_id)
    db.execute(insert(Follow).values(reader_id=user.id, author_id=user_id).on_conflict_do_nothing())
    user.feed_version = uuid4()
    db.commit()
    return Success()


@router.delete("/{user_id}/follow", summary="Отписаться", responses=errors(404))
def unfollow(user_id: UserId, db: Database, user: Viewer) -> Success:
    """Убрать из ленты публикации указанного автора."""
    require_user(db, user_id)
    db.execute(delete(Follow).where(Follow.reader_id == user.id, Follow.author_id == user_id))
    user.feed_version = uuid4()
    db.commit()
    return Success()
