FROM python:3.11-slim

WORKDIR /app


COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# При старте: ждём postgres, миграции, загрузка данных (если пусто), бот
CMD ["python", "main.py"]
