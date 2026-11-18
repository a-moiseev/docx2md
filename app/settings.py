import os

MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "50"))
PANDOC_TIMEOUT = float(os.environ.get("PANDOC_TIMEOUT", "120"))

# модели по умолчанию; можно переопределить в запросе
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-6-luna")

# картинки
LLM_CONCURRENCY = int(os.environ.get("LLM_CONCURRENCY", "6"))  # одновременных запросов на документ
IMAGE_MAX_SIDE = int(
    os.environ.get("IMAGE_MAX_SIDE", "1568")
)  # больше провайдеры всё равно ужимают
IMAGE_MIN_SIDE = int(os.environ.get("IMAGE_MIN_SIDE", "64"))  # меньше — иконки, не описываем
