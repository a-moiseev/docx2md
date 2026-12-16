"""Admin: API tokens in the DB — list, issue (the token is shown once), revoke."""

import asyncio
import re
from datetime import UTC, datetime

from sqladmin import BaseView, ModelView, action, expose
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from starlette.requests import Request
from starlette.responses import RedirectResponse

from app import db
from app.auth import new_token, token_hash
from app.models import ApiToken

NAME_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")


def _dt(v):
    return f"{v:%Y-%m-%d %H:%M}" if v else "—"


class ApiTokenAdmin(ModelView, model=ApiToken):
    name = "Token"
    name_plural = "API tokens"
    icon = "fa-solid fa-key"
    category = "Access"
    can_create = False  # issued on the "Issue token" page: the token itself is shown once
    can_delete = False  # revoked rather than deleted: history is kept
    can_export = False
    column_list = [
        ApiToken.name,
        ApiToken.prefix,
        "active",
        ApiToken.created_at,
        ApiToken.created_by,
        ApiToken.last_used_at,
        ApiToken.revoked_at,
        ApiToken.comment,
    ]
    column_details_exclude_list = [ApiToken.token_hash]
    form_columns = [ApiToken.comment]  # only the comment is editable
    column_default_sort = ("created_at", True)
    column_searchable_list = [ApiToken.name, ApiToken.prefix]
    column_labels = {
        ApiToken.name: "Client",
        ApiToken.prefix: "Token prefix",
        "active": "Active",
        ApiToken.created_at: "Issued",
        ApiToken.created_by: "Issued by",
        ApiToken.last_used_at: "Last used",
        ApiToken.revoked_at: "Revoked",
        ApiToken.comment: "Comment",
    }
    column_formatters = {
        ApiToken.prefix: lambda m, a: f"{m.prefix}…",
        "active": lambda m, a: "yes" if m.active else "no",
        ApiToken.created_at: lambda m, a: _dt(m.created_at),
        ApiToken.last_used_at: lambda m, a: _dt(m.last_used_at),
        ApiToken.revoked_at: lambda m, a: _dt(m.revoked_at),
    }
    column_formatters_detail = column_formatters

    @action(
        name="revoke",
        label="Revoke",
        confirmation_message="Revoke the selected tokens? Requests with them will be rejected right away.",
    )
    async def revoke(self, request: Request):
        pks = [int(p) for p in request.query_params.get("pks", "").split(",") if p.isdigit()]

        def _revoke():
            with db.session() as s:
                s.execute(
                    update(ApiToken)
                    .where(ApiToken.id.in_(pks), ApiToken.revoked_at.is_(None))
                    .values(revoked_at=datetime.now(UTC))
                )
                s.commit()

        if pks:
            await asyncio.to_thread(_revoke)
        return RedirectResponse(request.url_for("admin:list", identity=self.identity), 302)


def issue(name: str, comment: str | None, by: str | None) -> str:
    """Creates a token and returns it (the only time). ValueError carries a readable error."""
    if not NAME_RE.fullmatch(name):
        raise ValueError("Client name: Latin letters, digits, dot, hyphen, underscore (up to 64)")
    token = new_token()
    with db.session() as s:
        if s.scalars(select(ApiToken).where(ApiToken.name == name)).first():
            raise ValueError(
                f'Client "{name}" already exists: revoke the old token or choose another name'
            )
        s.add(
            ApiToken(
                name=name,
                token_hash=token_hash(token),
                prefix=token[:12],
                comment=comment or None,
                created_by=by,
            )
        )
        try:
            s.commit()
        except IntegrityError:
            raise ValueError(f'Client "{name}" already exists')
    return token


class NewTokenView(BaseView):
    name = "Issue token"
    icon = "fa-solid fa-plus"
    category = "Access"

    @expose("/tokens/new", methods=["GET", "POST"])
    async def new(self, request: Request):
        ctx = {"token": None, "error": None, "name": "", "comment": ""}
        if request.method == "POST":
            form = await request.form()
            name = ctx["name"] = str(form.get("name", "")).strip()
            comment = ctx["comment"] = str(form.get("comment", "")).strip()
            try:
                ctx["token"] = await asyncio.to_thread(
                    issue, name, comment, request.session.get("admin")
                )
            except ValueError as e:
                ctx["error"] = str(e)
        response = await self.templates.TemplateResponse(request, "new_token.html", context=ctx)
        response.headers["Cache-Control"] = "no-store"  # the page with the token is not cached
        return response
