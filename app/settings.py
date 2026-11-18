import os

MAX_UPLOAD_MB = int(os.environ.get("MAX_UPLOAD_MB", "50"))
PANDOC_TIMEOUT = float(os.environ.get("PANDOC_TIMEOUT", "120"))
