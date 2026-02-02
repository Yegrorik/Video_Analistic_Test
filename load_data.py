"""
Скрипт загрузки JSON-файла с данными в PostgreSQL.

Использование:
    python load_data.py path/to/data.json
    python load_data.py https://example.com/data.json  # скачает по URL
    python load_data.py https://drive.google.com/file/d/ID/view?usp=sharing  # Google Drive

При запуске через Docker данные загружаются автоматически при первом старте (если БД пуста).
"""
import asyncio
import json
import re
import sys
from pathlib import Path
from uuid import UUID

import aiohttp
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from models.database import Video, VideoSnapshot, async_session_factory


def _parse_uuid(val) -> UUID:
    """Приводит значение к UUID."""
    if isinstance(val, UUID):
        return val
    return UUID(str(val))


def _parse_datetime(val):
    """Приводит значение к datetime. Поддерживает строки ISO и объекты datetime."""
    if val is None:
        return None
    if hasattr(val, "year"):  # уже datetime/date
        return val
    s = str(val)
    if "T" in s:
        from datetime import datetime
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    return val


def _normalize_drive_url(url: str) -> str:
    """Преобразует ссылку Google Drive (view) в прямую ссылку на скачивание."""
    m = re.search(r"drive\.google\.com/file/d/([a-zA-Z0-9_-]+)", url)
    if m:
        return f"https://drive.google.com/uc?export=download&id={m.group(1)}"
    return url


async def fetch_json_from_url(url: str) -> list:
    """Скачивает JSON по URL (поддерживает Google Drive)."""
    url = _normalize_drive_url(url)
    async with aiohttp.ClientSession() as session:
        async with session.get(url) as resp:
            resp.raise_for_status()
            text = await resp.text()
            data = json.loads(text)
            if isinstance(data, dict):
                return data.get("videos", [])
            return data if isinstance(data, list) else []


def load_json_from_file(path: str) -> list:
    """Загружает JSON из локального файла."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict):
        return data.get("videos", [])
    return data if isinstance(data, list) else []


async def load_to_db(videos: list) -> None:
    """Загружает данные в PostgreSQL через SQLAlchemy."""
    async with async_session_factory() as session:
        await session.execute(delete(VideoSnapshot))
        await session.execute(delete(Video))
        await session.commit()

        for video in videos:
            video_id = _parse_uuid(video["id"])
            creator_id = _parse_uuid(video["creator_id"])
            video_created_at = _parse_datetime(video["video_created_at"])
            views_count = video.get("views_count", 0) or 0
            likes_count = video.get("likes_count", 0) or 0
            comments_count = video.get("comments_count", 0) or 0
            reports_count = video.get("reports_count", 0) or 0
            created_at = _parse_datetime(video.get("created_at", video["video_created_at"]))
            updated_at = _parse_datetime(video.get("updated_at", created_at))

            stmt = insert(Video).values(
                id=video_id,
                creator_id=creator_id,
                video_created_at=video_created_at,
                views_count=views_count,
                likes_count=likes_count,
                comments_count=comments_count,
                reports_count=reports_count,
                created_at=created_at,
                updated_at=updated_at,
            ).on_conflict_do_update(
                index_elements=["id"],
                set_={
                    "views_count": views_count,
                    "likes_count": likes_count,
                    "comments_count": comments_count,
                    "reports_count": reports_count,
                    "updated_at": updated_at,
                },
            )
            await session.execute(stmt)

            snapshots = video.get("snapshots") or video.get("video_snapshots") or []
            for snap in snapshots:
                snap_id = _parse_uuid(snap["id"])
                snap_views = snap.get("views_count", 0) or 0
                snap_likes = snap.get("likes_count", 0) or 0
                snap_comments = snap.get("comments_count", 0) or 0
                snap_reports = snap.get("reports_count", 0) or 0
                delta_views = snap.get("delta_views_count", 0) or 0
                delta_likes = snap.get("delta_likes_count", 0) or 0
                delta_comments = snap.get("delta_comments_count", 0) or 0
                delta_reports = snap.get("delta_reports_count", 0) or 0
                snap_created_at = _parse_datetime(snap["created_at"])
                snap_updated_at = _parse_datetime(snap.get("updated_at", snap_created_at))

                stmt = insert(VideoSnapshot).values(
                    id=snap_id,
                    video_id=video_id,
                    views_count=snap_views,
                    likes_count=snap_likes,
                    comments_count=snap_comments,
                    reports_count=snap_reports,
                    delta_views_count=delta_views,
                    delta_likes_count=delta_likes,
                    delta_comments_count=delta_comments,
                    delta_reports_count=delta_reports,
                    created_at=snap_created_at,
                    updated_at=snap_updated_at,
                ).on_conflict_do_update(
                    index_elements=["id"],
                    set_={
                        "views_count": snap_views,
                        "likes_count": snap_likes,
                        "comments_count": snap_comments,
                        "reports_count": snap_reports,
                        "delta_views_count": delta_views,
                        "delta_likes_count": delta_likes,
                        "delta_comments_count": delta_comments,
                        "delta_reports_count": delta_reports,
                        "updated_at": snap_updated_at,
                    },
                )
                await session.execute(stmt)

        await session.commit()
        print(f"Загружено {len(videos)} видео и их снапшоты.")


async def load_if_empty(data_url: str) -> bool:
    """
    Загружает данные из URL, если таблица videos пуста.
    Возвращает True, если загрузка выполнена.
    """
    async with async_session_factory() as session:
        result = await session.execute(select(func.count()).select_from(Video))
        if result.scalar() > 0:
            return False
    videos = await fetch_json_from_url(data_url)
    if not videos:
        return False
    await load_to_db(videos)
    return True


async def main() -> None:
    if len(sys.argv) < 2:
        print("Использование: python load_data.py <путь_к_json_или_url>")
        print("Пример: python load_data.py data.json")
        print("Пример: python load_data.py https://example.com/data.json")
        sys.exit(1)

    source = sys.argv[1].strip()

    if source.startswith(("http://", "https://")):
        print(f"Скачивание с {source}...")
        videos = await fetch_json_from_url(source)
    else:
        path = Path(source)
        if not path.exists():
            print(f"Файл не найден: {path}")
            sys.exit(1)
        print(f"Чтение из {path}...")
        videos = load_json_from_file(str(path))

    if not videos:
        print("Ошибка: массив videos пуст или не найден в JSON.")
        sys.exit(1)

    print(f"Найдено {len(videos)} видео. Загрузка в БД...")
    await load_to_db(videos)
    print("Готово!")


if __name__ == "__main__":
    asyncio.run(main())
