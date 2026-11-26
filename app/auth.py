"""Bearer-токены: выдаются в админке, в БД хранится только sha256. Отозванный не работает сразу."""

import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request

from sqlalchemy import select, update

from app import db
from app.models import ApiToken

log = logging.getLogger("docx2md")

TOKEN_PREFIX = "d2m_"
LAST_USED_EVERY = timedelta(minutes=1)  # last_used_at обновляем не чаще — меньше записей в БД


def require_token(request: Request) -> str:
    """Проверяет Authorization: Bearer <токен>, возвращает имя клиента."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    unauthorized = HTTPException(
        401, "Нужен заголовок Authorization: Bearer <токен>", {"WWW-Authenticate": "Bearer"}
    )
    if scheme.lower() != "bearer" or not token.strip():
        raise unauthorized
    token = token.strip()
    try:
        name = check_db_token(token)
    except Exception:  # БД недоступна — не пускаем, но и не 500 с трейсом клиенту
        log.exception("auth: БД недоступна")
        raise HTTPException(503, "Авторизация временно недоступна")
    if name is None:  # в лог попадёт итоговой записью запроса с IP
        raise unauthorized
    request.state.client_name = name
    return name


def new_token() -> str:
    return TOKEN_PREFIX + secrets.token_hex(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def check_db_token(token: str) -> str | None:
    """Имя клиента по токену из БД. Ищем по sha256 — сравнивать посимвольно нечего."""
    if not token.startswith(TOKEN_PREFIX):
        return None
    now = datetime.now(timezone.utc)
    with db.session() as s:
        row = s.scalars(select(ApiToken).where(ApiToken.token_hash == token_hash(token))).first()
        if row is None or row.revoked_at is not None:
            return None
        last = row.last_used_at
        if last is not None and last.tzinfo is None:  # sqlite отдаёт без пояса
            last = last.replace(tzinfo=timezone.utc)
        if last is None or now - last > LAST_USED_EVERY:
            s.execute(update(ApiToken).where(ApiToken.id == row.id).values(last_used_at=now))
            s.commit()
        return row.name
