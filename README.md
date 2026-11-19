# docx2md

HTTP-сервис: принимает `.docx`, возвращает Markdown для LLM-агента. Картинки описывает vision-модель (Claude или GPT).

Стек: Python, FastAPI, pandoc.

Статус: в разработке.

## Доступ

Запросы к `/v1/*` — с заголовком `Authorization: Bearer <токен>`. Токены лежат в `tokens.json`
(`{"n8n": "<токен>", ...}`, не короче 32 символов, сгенерировать: `openssl rand -hex 32`),
путь — `API_TOKENS_FILE` (по умолчанию `/run/secrets/docx2md/tokens.json`). Файл перечитывается
при изменении, рестарт не нужен. `/docs` включается `ENABLE_DOCS=1`.
