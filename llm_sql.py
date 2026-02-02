"""
Модуль преобразования естественного языка в SQL с помощью Groq LLM.
"""
import re
from groq import AsyncGroq

from config import settings

SCHEMA_DESCRIPTION = """
## Схема базы данных PostgreSQL

### Таблица videos (итоговая статистика по каждому видео)
- id UUID — идентификатор видео
- creator_id UUID — идентификатор креатора
- video_created_at TIMESTAMPTZ — дата и время публикации видео
- views_count BIGINT — финальное количество просмотров
- likes_count BIGINT — финальное количество лайков
- comments_count BIGINT — финальное количество комментариев
- reports_count BIGINT — финальное количество жалоб
- created_at, updated_at — служебные поля

### Таблица video_snapshots (почасовые замеры по каждому видео)
- id UUID — идентификатор снапшота
- video_id UUID — ссылка на видео (FK на videos.id)
- views_count, likes_count, comments_count, reports_count — значения на момент замера
- delta_views_count, delta_likes_count, delta_comments_count, delta_reports_count — приращение с прошлого замера
- created_at TIMESTAMPTZ — время замера (раз в час)

## Правила формирования SQL

1. Для подсчёта видео используй таблицу videos.
2. Для приростов (например "на сколько выросли просмотры 28 ноября") используй video_snapshots и SUM(delta_*).
3. Даты в запросах: "28 ноября 2025" → DATE '2025-11-28'; "с 1 по 5 ноября 2025" → video_created_at >= '2025-11-01' AND video_created_at <= '2025-11-05 23:59:59'.
4. Для video_snapshots по дате: WHERE (created_at AT TIME ZONE 'UTC')::date = '2025-11-28' или WHERE created_at >= '2025-11-28 00:00:00+00' AND created_at < '2025-11-29 00:00:00+00'.
5. "Сколько разных видео получали новые просмотры" → COUNT(DISTINCT video_id) из video_snapshots где delta_views_count > 0.
6. creator_id в запросах — это UUID, передавай как есть в кавычках.
7. Возвращай ТОЛЬКО один столбец с числом. Используй подзапрос если нужно: SELECT (SELECT COUNT(*) ...) AS result.
"""

SYSTEM_PROMPT = f"""Ты — эксперт по SQL для PostgreSQL. Твоя задача: по вопросу на русском языке сформировать ОДИН SQL-запрос.

{SCHEMA_DESCRIPTION}

ВАЖНО:
- Отвечай ТОЛЬКО валидным SQL-запросом, без пояснений, без markdown, без ```sql.
- Запрос должен возвращать ровно одну строку с одним числовым значением.
- Не используй комментарии в SQL.
- Все даты в UTC. Для фильтрации по дате используй DATE(... AT TIME ZONE 'UTC') или приведение к date.
"""


async def query_to_sql(user_query: str) -> str:
    """Преобразует вопрос на естественном языке в SQL-запрос."""
    if not settings.GROQ_API_KEY:
        raise ValueError("GROQ_API_KEY не задан в .env")
    client = AsyncGroq(api_key=settings.GROQ_API_KEY)
    response = await client.chat.completions.create(
        model=settings.GROQ_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_query},
        ],
        temperature=0,
        max_tokens=500,
    )
    raw = response.choices[0].message.content.strip()
    # Убираем markdown-обёртку если модель всё же добавила
    if raw.startswith("```"):
        raw = re.sub(r"^```\w*\n?", "", raw)
        raw = re.sub(r"\n?```\s*$", "", raw)
    return raw.strip()
