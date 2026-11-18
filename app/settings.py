import os

MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "50"))
PANDOC_TIMEOUT = float(os.environ.get("PANDOC_TIMEOUT", "120"))

# модели по умолчанию; можно переопределить в запросе
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-6-luna")
