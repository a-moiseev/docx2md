"""Bearer tokens: issued in the admin panel, only sha256 is stored. Revocation is immediate."""

import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, Request
from sqlalchemy import select, update

from app import db
from app.models import ApiToken

log = logging.getLogger("docx2md")

TOKEN_PREFIX = "d2m_"
LAST_USED_EVERY = timedelta(
    minutes=1
)  # last_used_at is updated at most this often: fewer DB writes


def require_token(request: Request) -> str:
    """Checks Authorization: Bearer <token>, returns the client name."""
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    unauthorized = HTTPException(
        401, "Authorization: Bearer <token> header required", {"WWW-Authenticate": "Bearer"}
    )
    if scheme.lower() != "bearer" or not token.strip():
        raise unauthorized
    token = token.strip()
    try:
        name = check_db_token(token)
    except Exception:  # DB unavailable: deny access, but without a 500 and a traceback
        log.exception("auth: database unavailable")
        raise HTTPException(503, "Authorization is temporarily unavailable")
    if name is None:  # logged in the request summary record together with the IP
        raise unauthorized
    request.state.client_name = name
    return name


def new_token() -> str:
    return TOKEN_PREFIX + secrets.token_hex(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def check_db_token(token: str) -> str | None:
    """Client name for a token. Looked up by sha256, so there is nothing to compare char by char."""
    if not token.startswith(TOKEN_PREFIX):
        return None
    now = datetime.now(UTC)
    with db.session() as s:
        row = s.scalars(select(ApiToken).where(ApiToken.token_hash == token_hash(token))).first()
        if row is None or row.revoked_at is not None:
            return None
        last = row.last_used_at
        if last is not None and last.tzinfo is None:  # sqlite returns naive datetimes
            last = last.replace(tzinfo=UTC)
        if last is None or now - last > LAST_USED_EVERY:
            s.execute(update(ApiToken).where(ApiToken.id == row.id).values(last_used_at=now))
            s.commit()
        return row.name
