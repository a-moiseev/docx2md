"""Админка на sqladmin: /admin."""

from fastapi import FastAPI
from sqladmin import Admin
from sqladmin.i18n import I18nConfig

from app import db, settings
from app.admin.auth import AdminAuth, secret_key
from app.admin.views import ConversionAdmin

PREFIX = "/admin"


def setup_admin(app: FastAPI) -> Admin:
    admin = Admin(
        app,
        session_maker=db.SessionMaker,
        base_url=PREFIX,
        title="docx2md",
        authentication_backend=AdminAuth(
            secret_key=secret_key(),
            same_site="strict",
            max_age=12 * 3600,
            https_only=settings.ADMIN_COOKIE_SECURE,
        ),
        i18n_config=I18nConfig(default_locale="ru", language_header_name=None),
    )
    admin.add_view(ConversionAdmin)
    return admin
