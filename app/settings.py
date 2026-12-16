import os


def _int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


MAX_UPLOAD_MB = _int("MAX_UPLOAD_MB", 50)
PANDOC_TIMEOUT = float(os.environ.get("PANDOC_TIMEOUT", "120"))

# default models; can be overridden per request
ANTHROPIC_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-haiku-5-5")
OPENAI_MODEL = os.environ.get("OPENAI_MODEL", "gpt-6-luna")

# images
LLM_CONCURRENCY = _int("LLM_CONCURRENCY", 6)  # concurrent requests per document
IMAGE_MAX_SIDE = _int("IMAGE_MAX_SIDE", 1568)  # providers downscale larger ones anyway
IMAGE_MIN_SIDE = _int("IMAGE_MIN_SIDE", 64)  # smaller ones are icons, not described

# untrusted input protection
MAX_UNZIPPED_MB = _int("MAX_UNZIPPED_MB", 300)  # docx is a zip: total size unpacked
MAX_ZIP_ENTRY_MB = _int("MAX_ZIP_ENTRY_MB", 100)  # a single archive entry
MAX_ZIP_ENTRIES = _int("MAX_ZIP_ENTRIES", 5000)
MAX_ZIP_RATIO = _int("MAX_ZIP_RATIO", 200)  # higher compression looks like a zip bomb
MAX_IMAGES = _int("MAX_IMAGES", 200)  # images described per document (paid calls)
MAX_EMBEDS = _int("MAX_EMBEDS", 20)  # embedded documents per document
IMAGE_MAX_PIXELS = _int("IMAGE_MAX_PIXELS", 40_000_000)  # larger ones are not opened (Pillow bomb)
PANDOC_MAX_MEM = os.environ.get("PANDOC_MAX_MEM", "512m")  # pandoc process memory limit
PANDOC_CONCURRENCY = _int("PANDOC_CONCURRENCY", 2)  # concurrent pandoc runs per process
CONVERT_CONCURRENCY = _int("CONVERT_CONCURRENCY", 4)  # concurrent conversions per process
CONVERT_QUEUE = _int("CONVERT_QUEUE", 16)  # requests waiting for a slot; beyond that, 503
UPLOAD_CHUNK_KB = _int("UPLOAD_CHUNK_KB", 1024)  # uploads are copied to disk in chunks
LLM_GLOBAL_CONCURRENCY = _int("LLM_GLOBAL_CONCURRENCY", 12)  # concurrent LLM requests per process

# access
ENABLE_DOCS = os.environ.get("ENABLE_DOCS", "0") == "1"  # /docs and /openapi.json

# logs
LOG_FORMAT = os.environ.get("LOG_FORMAT", "json")  # json for Kibana, text for local runs
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO")

# DB: journal, tokens, prompts. In a cluster: Postgres (postgresql+psycopg://…) or sqlite on a PVC
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///docx2md.sqlite")

# admin panel: {"secret_key": "...", "users": {"login": "pbkdf2_sha256$…"}} from a Secret
ADMIN_FILE = os.environ.get("ADMIN_FILE", "/run/secrets/docx2md/admin.json")
ADMIN_COOKIE_SECURE = os.environ.get("ADMIN_COOKIE_SECURE", "0") == "1"  # enable behind HTTPS
LLM_PRICES = os.environ.get("LLM_PRICES", "")  # {"model": [input, output]}, $ per 1M tokens
