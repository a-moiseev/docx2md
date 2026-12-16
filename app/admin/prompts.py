"""Admin: prompt versions — list, new version (based on the main one), "make main"."""

import asyncio

from markupsafe import Markup, escape
from sqladmin import BaseView, ModelView, action, expose
from starlette.requests import Request
from starlette.responses import RedirectResponse

from app.models import Prompt
from app.prompts import active_prompt, create_version, make_default


def _dt(v):
    return f"{v:%Y-%m-%d %H:%M}" if v else "—"


class PromptAdmin(ModelView, model=Prompt):
    name = "Prompt"
    name_plural = "Prompts"
    icon = "fa-solid fa-message"
    category = "Prompts"
    can_create = False  # new versions have their own page, prefilled with the main version's text
    can_delete = False  # the journal refers to versions: never deleted
    can_export = False
    form_columns = [Prompt.comment]  # a version's text never changes
    column_list = [
        Prompt.name,
        Prompt.version,
        Prompt.is_default,
        Prompt.created_at,
        Prompt.created_by,
        Prompt.comment,
        Prompt.text,
    ]
    column_default_sort = [("name", False), ("version", True)]
    column_labels = {
        Prompt.name: "Prompt",
        Prompt.version: "Version",
        Prompt.is_default: "Main",
        Prompt.created_at: "Created",
        Prompt.created_by: "Created by",
        Prompt.comment: "What changed",
        Prompt.text: "Text",
    }
    column_formatters = {
        Prompt.version: lambda m, a: f"v{m.version}",
        Prompt.is_default: lambda m, a: "✔" if m.is_default else "",
        Prompt.created_at: lambda m, a: _dt(m.created_at),
        Prompt.text: lambda m, a: (m.text[:120] + "…") if len(m.text) > 120 else m.text,
    }
    column_formatters_detail = {
        Prompt.version: lambda m, a: f"v{m.version}",
        Prompt.is_default: lambda m, a: "yes" if m.is_default else "no",
        Prompt.created_at: lambda m, a: _dt(m.created_at),
        Prompt.text: lambda m, a: Markup(
            f'<pre style="white-space: pre-wrap">{escape(m.text)}</pre>'
        ),
    }

    @action(
        name="make-default",
        label="Make main",
        confirmation_message="Make this version the main one? The next requests will describe images with it.",
    )
    async def make_default(self, request: Request):
        pks = [int(p) for p in request.query_params.get("pks", "").split(",") if p.isdigit()]
        if len(pks) == 1:  # exactly one main version
            await asyncio.to_thread(make_default, pks[0])
        return RedirectResponse(request.url_for("admin:list", identity=self.identity), 302)


class NewPromptView(BaseView):
    name = "New version"
    icon = "fa-solid fa-plus"
    category = "Prompts"

    @expose("/prompts/new", methods=["GET", "POST"])
    async def new(self, request: Request):
        current = await asyncio.to_thread(active_prompt)
        ctx = {"current": current, "text": current.text, "comment": "", "error": None}
        if request.method == "POST":
            form = await request.form()
            text = ctx["text"] = str(form.get("text", ""))
            comment = ctx["comment"] = str(form.get("comment", "")).strip()
            try:
                p = await asyncio.to_thread(
                    create_version, text, comment, request.session.get("admin")
                )
                if form.get("make_default"):
                    await asyncio.to_thread(make_default, p.id)
                return RedirectResponse(
                    request.url_for("admin:details", identity="prompt", pk=p.id), 302
                )
            except ValueError as e:
                ctx["error"] = str(e)
        return await self.templates.TemplateResponse(request, "new_prompt.html", context=ctx)
