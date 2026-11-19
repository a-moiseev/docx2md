import os


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


MAX_UPLOAD_MB = _int("MAX_UPLOAD_MB", 50)
PANDOC_TIMEOUT = float(os.environ.get("PANDOC_TIMEOUT", "120"))

# модели по умолчанию; можно переопределить в запросе
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-6-luna")

# картинки
LLM_CONCURRENCY = _int("LLM_CONCURRENCY", 6)  # одновременных запросов на документ
IMAGE_MAX_SIDE = _int("IMAGE_MAX_SIDE", 1568)  # больше провайдеры всё равно ужимают
IMAGE_MIN_SIDE = _int("IMAGE_MIN_SIDE", 64)  # меньше — иконки, не описываем

# защита от недоверенного входа
MAX_UNZIPPED_MB = _int("MAX_UNZIPPED_MB", 300)  # docx — zip: суммарно после распаковки
MAX_ZIP_ENTRY_MB = _int("MAX_ZIP_ENTRY_MB", 100)  # один элемент архива
MAX_ZIP_ENTRIES = _int("MAX_ZIP_ENTRIES", 5000)
MAX_ZIP_RATIO = _int("MAX_ZIP_RATIO", 200)  # сжатие сильнее — похоже на zip-бомбу
MAX_IMAGES = _int("MAX_IMAGES", 200)  # описываемых картинок на документ (платные вызовы)
MAX_EMBEDS = _int("MAX_EMBEDS", 20)  # вложенных документов на документ
IMAGE_MAX_PIXELS = _int("IMAGE_MAX_PIXELS", 40_000_000)  # больше — не открываем (Pillow-бомба)
PANDOC_MAX_MEM = os.environ.get("PANDOC_MAX_MEM", "512m")  # лимит памяти процесса pandoc
PANDOC_CONCURRENCY = _int("PANDOC_CONCURRENCY", 2)  # pandoc одновременно на весь сервис
LLM_GLOBAL_CONCURRENCY = _int("LLM_GLOBAL_CONCURRENCY", 12)  # запросов к LLM на весь сервис

# доступ
API_TOKENS_FILE = os.environ.get("API_TOKENS_FILE", "/run/secrets/docx2md/tokens.json")
ENABLE_DOCS = os.environ.get("ENABLE_DOCS", "0") == "1"  # /docs и /openapi.json

# логи
LOG_FORMAT = os.environ.get("LOG_FORMAT", "json")  # json — для Kibana, text — локально
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")

# БД: журнал, токены, промпты. В кластере — Postgres (postgresql+psycopg://…) или sqlite на PVC
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///docx2md.sqlite")

# админка: {"secret_key": "...", "users": {"логин": "pbkdf2_sha256$…"}} из Secret
ADMIN_FILE = os.environ.get("ADMIN_FILE", "/run/secrets/docx2md/admin.json")
ADMIN_COOKIE_SECURE = os.environ.get("ADMIN_COOKIE_SECURE", "0") == "1"  # за HTTPS — включить
LLM_PRICES = os.environ.get("LLM_PRICES", "")  # {"модель": [вход, выход]} — $ за 1M токенов
