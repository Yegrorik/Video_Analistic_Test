"""
Telegram-бот для аналитики по видео на основе запросов на естественном языке.
"""
import asyncio
import logging

from sqlalchemy import text
from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message

from config import settings
from llm_sql import query_to_sql
from models.database import async_session_factory

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


async def execute_query(sql: str) -> str:
    """Выполняет SQL и возвращает единственное числовое значение."""
    async with async_session_factory() as session:
        result = await session.execute(text(sql))
        row = result.fetchone()
        if row is None:
            return "0"
        val = row[0]
        if val is None:
            return "0"
        return str(int(val))


async def cmd_start(message: Message) -> None:
    """Приветствие по команде /start."""
    await message.answer(
        "Привет! Задайте вопрос на русском языке о видео и статистике. "
        "Например: «Сколько всего видео есть в системе?»"
    )


async def handle_message(message: Message) -> None:
    """Обрабатывает текстовое сообщение: NL → SQL → число."""
    text_msg = (message.text or "").strip()
    if not text_msg:
        await message.answer("Отправьте вопрос на русском языке.")
        return

    try:
        sql = await query_to_sql(text_msg)
        logger.info("Generated SQL: %s", sql)
        result = await execute_query(sql)
        await message.answer(result)
    except Exception as e:
        logger.exception("Error processing query")
        await message.answer(f"Ошибка: {str(e)}")


async def main() -> None:
    if not settings.BOT_TOKEN:
        raise ValueError("Установите BOT_TOKEN в переменных окружения или .env")

    bot = Bot(token=settings.BOT_TOKEN)
    dp = Dispatcher()

    dp.message.register(cmd_start, Command("start"))
    dp.message.register(handle_message)

    logger.info("Bot starting...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
