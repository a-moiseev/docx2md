"""Вход в админку: логины и хеши паролей из admin.json (Kubernetes Secret).

Формат хеша как в Django: pbkdf2_sha256$<итерации>$<соль>$<base64>.
Хеш делается командой: python -m app.admin.passwd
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
    """Читаем при каждом входе: новый админ или отозванный — без рестарта."""
    try:
        with open(settings.ADMIN_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        log.warning("админка: файл %s не прочитан: %s", settings.ADMIN_FILE, e)
        return {}
    return data if isinstance(data, dict) else {}


def secret_key() -> str:
    """Ключ подписи cookie сессии. Нет в файле — случайный: сессии сбросятся при рестарте."""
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
        # хеш считаем и для несуществующего логина — по времени не отличить
        ok = check_password(password, encoded or hash_password("x", "x" * 32))
        if ok and encoded:
            request.session.update({"admin": login})
            log.info("админка: вход %s", login)
            return True
        log.warning("админка: неудачный вход %r", login[:64])
        await asyncio.sleep(1)  # перебор паролей — не быстрее раза в секунду на запрос
        return False

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        login = request.session.get("admin")
        users = read_config().get("users") or {}
        return bool(login) and isinstance(users, dict) and login in users  # удалён — выходит
