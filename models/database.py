"""Модели SQLAlchemy и асинхронная настройка БД."""
from datetime import datetime
from typing import AsyncGenerator
from uuid import UUID

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from config import settings

ASYNC_DATABASE_URL = settings.get_db_url()


class Base(DeclarativeBase):
    """Базовый класс для моделей."""
    pass


class Video(Base):
    """Итоговая статистика по каждому видео."""

    __tablename__ = "videos"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    creator_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    video_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    views_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    likes_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    comments_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    reports_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    snapshots: Mapped[list["VideoSnapshot"]] = relationship(
        "VideoSnapshot",
        back_populates="video",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("idx_videos_creator_id", "creator_id"),
        Index("idx_videos_video_created_at", "video_created_at"),
        Index("idx_videos_views_count", "views_count"),
    )


class VideoSnapshot(Base):
    """Почасовые замеры статистики по каждому видео."""

    __tablename__ = "video_snapshots"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    video_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("videos.id", ondelete="CASCADE"),
        nullable=False,
    )
    views_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    likes_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    comments_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    reports_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    delta_views_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    delta_likes_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    delta_comments_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    delta_reports_count: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    video: Mapped["Video"] = relationship("Video", back_populates="snapshots")

    __table_args__ = (
        Index("idx_video_snapshots_video_id", "video_id"),
        Index("idx_video_snapshots_created_at", "created_at"),
    )


async_engine = create_async_engine(
    ASYNC_DATABASE_URL,
    echo=False,
)

async_session_factory = async_sessionmaker(
    async_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


async def get_async_session() -> AsyncGenerator[AsyncSession, None]:
    """Генератор асинхронных сессий."""
    async with async_session_factory() as session:
        yield session
