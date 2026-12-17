"""Таблицы PostgreSQL и связи, используемые при построении ленты."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Общие метаданные SQLAlchemy и Alembic."""


class User(Base):
    """Сотрудник с выданным ключом и версией персональной ленты."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    feed_version: Mapped[UUID] = mapped_column(default=uuid4)


class Follow(Base):
    """Направленная связь от читателя к автору."""

    __tablename__ = "follows"
    __table_args__ = (CheckConstraint("reader_id <> author_id", name="no_self_follow"),)

    reader_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    author_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class Tweet(Base):
    """Твит со временем публикации и упорядоченными вложениями."""

    __tablename__ = "tweets"

    id: Mapped[int] = mapped_column(primary_key=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    content: Mapped[str] = mapped_column(String(280))
    stamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    author: Mapped[User] = relationship(lazy="raise")
    media: Mapped[list["Media"]] = relationship(
        order_by="Media.position", viewonly=True, lazy="raise"
    )
    liked_by: Mapped[list[User]] = relationship(
        secondary="likes", order_by=User.id, viewonly=True, lazy="raise"
    )


class Like(Base):
    """Каждый сотрудник может оценить один твит только один раз."""

    __tablename__ = "likes"

    tweet_id: Mapped[int] = mapped_column(
        ForeignKey("tweets.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class Media(Base):
    """Изображение до и после публикации. Байты загружаются только по прямому запросу."""

    __tablename__ = "media"
    __table_args__ = (
        UniqueConstraint("tweet_id", "position"),
        CheckConstraint("(tweet_id IS NULL) = (position IS NULL)", name="position_with_tweet"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[UUID] = mapped_column(unique=True, default=uuid4)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    tweet_id: Mapped[int | None] = mapped_column(ForeignKey("tweets.id", ondelete="CASCADE"))
    position: Mapped[int | None]
    mime_type: Mapped[str] = mapped_column(String(32))
    data: Mapped[bytes] = mapped_column(deferred=True, deferred_raiseload=True)
