"""Admin login: usernames and password hashes from admin.json (a Kubernetes Secret).

Hash format as in Django: pbkdf2_sha256$<iterations>$<salt>$<base64>.
Make a hash with: python -m app.admin.passwd
"""

import asyncio
import base64
import hashlib
import hmac
import json
import logging
import secrets

from sqladmin.authentication import AuthenticationBackend
from starlette.requests import Request

from app import settings

log = logging.getLogger("docx2md")
ITERATIONS = 600_000


def hash_password(password: str, salt: str | None = None, iterations: int = ITERATIONS) -> str:
    salt = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), iterations)
    return f"pbkdf2_sha256${iterations}${salt}${base64.b64encode(dk).decode()}"


def check_password(password: str, encoded: str) -> bool:
    try:
        algo, iterations, salt, _ = encoded.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        return hmac.compare_digest(hash_password(password, salt, int(iterations)), encoded)
    except ValueError:
        return False


def read_config() -> dict:
    """Read on every login: added or removed admins take effect without a restart."""
    try:
        with open(settings.ADMIN_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        log.warning("админка: файл %s не прочитан: %s", settings.ADMIN_FILE, e)
        return {}
    return data if isinstance(data, dict) else {}


def secret_key() -> str:
    """Session cookie signing key. If missing from the file, a random one: sessions reset on restart."""
    key = read_config().get("secret_key")
    if isinstance(key, str) and len(key) >= 32:
        return key
    log.warning("админка: нет secret_key (≥32 символов) в %s — ключ случайный", settings.ADMIN_FILE)
    return secrets.token_hex(32)


class AdminAuth(AuthenticationBackend):
    async def login(self, request: Request) -> bool:
        form = await request.form()
        login, password = str(form.get("username", "")), str(form.get("password", ""))
        users = read_config().get("users") or {}
        encoded = users.get(login) if isinstance(users, dict) else None
        # hash even for an unknown login, so timing does not tell them apart
        ok = check_password(password, encoded or hash_password("x", "x" * 32))
        if ok and encoded:
            request.session.update({"admin": login})
            log.info("админка: вход %s", login)
            return True
        log.warning("админка: неудачный вход %r", login[:64])
        await asyncio.sleep(1)  # brute force: at most one attempt per second per request
        return False

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        login = request.session.get("admin")
        users = read_config().get("users") or {}
        return (
            bool(login) and isinstance(users, dict) and login in users
        )  # a removed admin is logged out
