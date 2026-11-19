"""Админка: токены API в БД — список, выдача (токен показывается один раз), отзыв."""

import asyncio
import re
from datetime import datetime, timezone

from sqladmin import BaseView, ModelView, action, expose
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from starlette.requests import Request
from starlette.responses import RedirectResponse

from app import db
from app.auth import get_store, new_token, token_hash
from app.models import ApiToken

NAME_RE = re.compile(r"[A-Za-z0-9._-]{1,64}")


def _dt(v):
    return f"{v:%Y-%m-%d %H:%M}" if v else "—"


class ApiTokenAdmin(ModelView, model=ApiToken):
    name = "Токен"
    name_plural = "Токены API"
    icon = "fa-solid fa-key"
    category = "Доступ"
    can_create = False  # выдаётся на странице «Выдать токен»: сам токен показываем один раз
    can_delete = False  # не удаляем, а отзываем — история остаётся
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
    form_columns = [ApiToken.comment]  # редактировать можно только комментарий
    column_default_sort = ("created_at", True)
    column_searchable_list = [ApiToken.name, ApiToken.prefix]
    column_labels = {
        ApiToken.name: "Клиент",
        ApiToken.prefix: "Начало токена",
        "active": "Активен",
        ApiToken.created_at: "Выдан",
        ApiToken.created_by: "Кем",
        ApiToken.last_used_at: "Последнее использование",
        ApiToken.revoked_at: "Отозван",
        ApiToken.comment: "Комментарий",
    }
    column_formatters = {
        ApiToken.prefix: lambda m, a: f"{m.prefix}…",
        "active": lambda m, a: "да" if m.active else "нет",
        ApiToken.created_at: lambda m, a: _dt(m.created_at),
        ApiToken.last_used_at: lambda m, a: _dt(m.last_used_at),
        ApiToken.revoked_at: lambda m, a: _dt(m.revoked_at),
    }
    column_formatters_detail = column_formatters

    @action(
        name="revoke",
        label="Отозвать",
        confirmation_message="Отозвать выбранные токены? Запросы с ними сразу перестанут проходить.",
    )
    async def revoke(self, request: Request):
        pks = [int(p) for p in request.query_params.get("pks", "").split(",") if p.isdigit()]

        def _revoke():
            with db.session() as s:
                s.execute(
                    update(ApiToken)
                    .where(ApiToken.id.in_(pks), ApiToken.revoked_at.is_(None))
                    .values(revoked_at=datetime.now(timezone.utc))
                )
                s.commit()

        if pks:
            await asyncio.to_thread(_revoke)
        return RedirectResponse(request.url_for("admin:list", identity=self.identity), 302)


def issue(name: str, comment: str | None, by: str | None) -> str:
    """Создаёт токен, возвращает его (единственный раз). ValueError — понятная ошибка."""
    if not NAME_RE.fullmatch(name):
        raise ValueError("Имя клиента: латиница, цифры, точка, дефис, подчёркивание (до 64)")
    if name in get_store().names():
        raise ValueError(f"Клиент «{name}» уже есть в tokens.json — выберите другое имя")
    token = new_token()
    with db.session() as s:
        if s.scalars(select(ApiToken).where(ApiToken.name == name)).first():
            raise ValueError(f"Клиент «{name}» уже есть — отзовите старый токен или назовите иначе")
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
            raise ValueError(f"Клиент «{name}» уже есть")
    return token


class NewTokenView(BaseView):
    name = "Выдать токен"
    icon = "fa-solid fa-plus"
    category = "Доступ"

    @expose("/tokens/new", methods=["GET", "POST"])
    async def new(self, request: Request):
        ctx = {"token": None, "error": None, "name": "", "comment": ""}
        if request.method == "POST":
            form = await request.form()
            ctx["name"] = str(form.get("name", "")).strip()
            ctx["comment"] = str(form.get("comment", "")).strip()
            try:
                ctx["token"] = await asyncio.to_thread(
                    issue, ctx["name"], ctx["comment"], request.session.get("admin")
                )
            except ValueError as e:
                ctx["error"] = str(e)
        response = await self.templates.TemplateResponse(request, "new_token.html", context=ctx)
        response.headers["Cache-Control"] = "no-store"  # страница с токеном не кешируется
        return response
