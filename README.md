# docx2md

HTTP-сервис: принимает `.docx`, возвращает Markdown для LLM-агента. Картинки описывает vision-модель (Claude или GPT).

Стек: Python, FastAPI, pandoc.

Статус: в разработке.

## Доступ

Запросы к `/v1/*` — с заголовком `Authorization: Bearer <токен>`. Токены выдаются в админке
(«Доступ → Выдать токен», в БД только хеш) или лежат в `tokens.json` из Secret
(`{"n8n": "<токен>", ...}`, не короче 32 символов, `openssl rand -hex 32`; путь — `API_TOKENS_FILE`,
по умолчанию `/run/secrets/docx2md/tokens.json`, файл необязателен и перечитывается без рестарта).
`/docs` включается `ENABLE_DOCS=1`.

## Логи

Одна строка JSON на событие в stdout, поля по ECS (для Kibana), свои поля — в `docx2md.*`.
На каждый запрос — итоговая запись: клиент, файл, статус, длительность, токены LLM, текст ошибки.
`X-Request-ID` из запроса (или сгенерированный) возвращается в ответе и есть в каждой записи.
`LOG_FORMAT=text` — читаемый формат локально, `LOG_LEVEL` — уровень (по умолчанию `INFO`).

## Админка

`/admin` — журнал запросов (только метаданные, без текста ТЗ), расход (цены моделей —
`LLM_PRICES='{"claude-haiku-5-5": [вход, выход]}'`, $ за 1M токенов), токены API. Вход по логину и паролю из
`admin.json` (`ADMIN_FILE`, по умолчанию `/run/secrets/docx2md/admin.json`):
`{"secret_key": "<openssl rand -hex 32>", "users": {"alex": "<хеш>"}}`.
Хеш пароля: `python -m app.admin.passwd`. За HTTPS — `ADMIN_COOKIE_SECURE=1`.

БД — `DATABASE_URL` (по умолчанию sqlite в `/data`; Postgres: `postgresql+psycopg://…`).
Миграции применяются при старте контейнера.
