"""Bearer-токены: из файла tokens.json (Kubernetes Secret) и из БД (выдаются в админке).

Файл {"имя клиента": "токен", ...} перечитывается при изменении, без рестарта. Файла может
не быть — тогда только токены из БД. Битый файл — все запросы отклоняются (503), а не
пропускаются: это ошибка настройки, её надо заметить.
В БД — только sha256 токена; отозванный токен не работает сразу.
"""

import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request

from sqlalchemy import select, update

from app import db, settings
from app.models import ApiToken

log = logging.getLogger("docx2md")

MIN_TOKEN_LEN = 32
TOKEN_PREFIX = "d2m_"
LAST_USED_EVERY = timedelta(minutes=1)  # last_used_at обновляем не чаще — меньше записей в БД


class TokenStore:
    def __init__(self, path: str):
        self.path = path
        self._key = None  # (inode, mtime, size) прочитанного файла
        self._tokens: dict[str, str] = {}  # токен → имя клиента
        self._error: str | None = "файл токенов не прочитан"
        self._lock = threading.Lock()

    def _reload(self) -> None:
        try:
            st = os.stat(self.path)  # Secret — symlink, stat идёт по нему
        except OSError:  # файла нет — работают только токены из БД
            self._key, self._tokens, self._error = None, {}, None
            return
        key = (st.st_ino, st.st_mtime_ns, st.st_size)
        if key == self._key:
            return
        with self._lock:
            if key == self._key:
                return
            self._key = key
            try:
                data = json.loads(open(self.path, encoding="utf-8").read())
                tokens = _parse(data)
            except (OSError, ValueError) as e:
                self._tokens, self._error = {}, f"битый файл токенов: {e}"
                log.error("auth: %s", self._error)
                return
            self._tokens, self._error = tokens, None
            log.info("auth: загружено токенов: %d (%s)", len(tokens), ", ".join(tokens.values()))

    def names(self) -> set[str]:
        self._reload()
        return set(self._tokens.values())

    def check(self, token: str) -> str | None:
        """Имя клиента или None. Сравнение за постоянное время."""
        self._reload()
        if self._error:
            raise HTTPException(503, "Авторизация не настроена")
        found = None
        for known, name in self._tokens.items():
            if hmac.compare_digest(known.encode(), token.encode()):
                found = name
        return found


def _parse(data) -> dict[str, str]:
    if not isinstance(data, dict) or not data:
        raise ValueError('ожидается непустой объект {"имя": "токен"}')
    tokens = {}
    for name, token in data.items():
        if not isinstance(token, str) or len(token) < MIN_TOKEN_LEN:
            raise ValueError(f"токен «{name}» короче {MIN_TOKEN_LEN} символов")
        if token in tokens:
            raise ValueError(f"у «{name}» и «{tokens[token]}» одинаковый токен")
        tokens[token] = name
    return tokens


_store: TokenStore | None = None


def get_store() -> TokenStore:
    global _store
    if _store is None or _store.path != settings.API_TOKENS_FILE:
        _store = TokenStore(settings.API_TOKENS_FILE)
    return _store


def require_token(request: Request) -> str:
    """Зависимость FastAPI: проверяет Authorization: Bearer <токен>, возвращает имя клиента."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    unauthorized = HTTPException(
        401, "Нужен заголовок Authorization: Bearer <токен>", {"WWW-Authenticate": "Bearer"}
    )
    if scheme.lower() != "bearer" or not token.strip():
        raise unauthorized
    token = token.strip()
    name = get_store().check(token) or check_db_token(token)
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
