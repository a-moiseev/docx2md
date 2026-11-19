"""Bearer-токены из файла tokens.json: {"имя клиента": "токен", ...}.

Файл монтируется из Kubernetes Secret. Перечитывается при изменении, без рестарта.
Нет файла или он битый — все запросы отклоняются (503), а не пропускаются.
"""

import hmac
import json
import logging
import os
import threading

from fastapi import HTTPException, Request

from app import settings

log = logging.getLogger("docx2md")

MIN_TOKEN_LEN = 32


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
        except OSError:
            self._key, self._tokens = None, {}
            self._error = f"нет файла токенов {self.path}"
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
    name = get_store().check(token.strip())
    if name is None:
        log.warning("auth: неверный токен с %s", request.client.host if request.client else "?")
        raise unauthorized
    request.state.client_name = name
    return name
