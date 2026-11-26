# docx2md

HTTP-сервис: принимает `.docx`, возвращает Markdown для LLM-агента. Картинки описывает vision-модель (Claude или GPT).

Стек: Python, FastAPI, pandoc.

Статус: в разработке.

## Доступ

Запросы к `/v1/*` — с заголовком `Authorization: Bearer <токен>`. Токены выдаются в админке
(«Доступ → Выдать токен»), в БД хранится только хеш. `/docs` включается `ENABLE_DOCS=1`.

## Админка

`/admin` — журнал запросов (только метаданные, без текста ТЗ), расход (цены моделей —
`LLM_PRICES='{"claude-haiku-5-5": [вход, выход]}'`, $ за 1M токенов), токены API, версии
промпта описания картинок (новая версия — на основе основной; текст версии не меняется,
основная выбирается действием «Сделать основной»). Вход по логину и паролю из
`admin.json` (`ADMIN_FILE`, по умолчанию `/run/secrets/docx2md/admin.json`):
`{"secret_key": "<openssl rand -hex 32>", "users": {"admin": "<хеш>"}}`.
Хеш пароля: `python -m app.admin.passwd`. За HTTPS — `ADMIN_COOKIE_SECURE=1`.

БД — `DATABASE_URL` (по умолчанию sqlite в `/data`; Postgres: `postgresql+psycopg://…`).
Миграции применяются при старте контейнера.
