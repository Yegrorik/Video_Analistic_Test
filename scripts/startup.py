"""
Скрипт запуска приложения в Docker.
Ждёт PostgreSQL, применяет миграции, загружает данные (если БД пуста), запускает бота.
"""
import asyncio
import os
import subprocess
import sys
import time


async def wait_for_postgres() -> None:
    """Ожидает готовности PostgreSQL."""
    from sqlalchemy import text
    from models.database import async_engine

    for attempt in range(30):
        try:
            async with async_engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            print("PostgreSQL готов.")
            return
        except Exception:
            if attempt == 0:
                print("Ожидание PostgreSQL...")
            time.sleep(2)
    print("PostgreSQL не доступен. Выход.")
    sys.exit(1)


def run_migrations() -> None:
    """Применяет миграции Alembic."""
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=os.getcwd(),
    )
    if result.returncode != 0:
        print("Ошибка применения миграций.")
        sys.exit(1)
    print("Миграции применены.")


async def ensure_data() -> None:
    """Загружает данные из DATA_URL, если таблица videos пуста."""
    try:
        from config import settings
        from load_data import load_if_empty

        url = getattr(settings, "DATA_URL", None)
        if url:
            if await load_if_empty(url):
                print("Данные загружены автоматически.")
            else:
                print("Данные уже есть или загрузка не требуется.")
    except Exception as e:
        print(f"Предупреждение при загрузке данных: {e}")


def main() -> None:
    asyncio.run(wait_for_postgres())
    run_migrations()
    asyncio.run(ensure_data())
    print("Запуск бота...")
    os.execv(sys.executable, [sys.executable, "main.py"])


if __name__ == "__main__":
    main()
