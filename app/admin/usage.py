"""Страница «Расход»: запросы, ошибки, картинки и токены LLM за период."""

import asyncio
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqladmin import BaseView, expose
from sqlalchemy import Integer, case, cast, func, select
from starlette.requests import Request

from app import db, settings
from app.models import Conversion

PERIODS = (1, 7, 30, 90)


def prices() -> dict[str, tuple[float, float]]:
    """LLM_PRICES='{"claude-haiku-5-5": [вход, выход], ...}' — $ за 1M токенов. Нет — без денег."""
    try:
        raw = json.loads(settings.LLM_PRICES or "{}")
        return {m: (float(p[0]), float(p[1])) for m, p in raw.items()}
    except (ValueError, TypeError, IndexError, AttributeError):
        return {}


@dataclass
class Row:
    key: tuple
    requests: int = 0
    errors: int = 0
    images: int = 0
    described: int = 0
    failed: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    avg_ms: int = 0
    cost: float | None = None


@dataclass
class Report:
    days: int
    total: Row
    by_client_model: list[Row] = field(default_factory=list)
    by_day: list[Row] = field(default_factory=list)
    has_prices: bool = False


def _cols():
    c = Conversion
    return [
        func.count(),
        func.sum(cast(c.status >= 400, Integer)),
        func.coalesce(func.sum(c.images), 0),
        func.coalesce(func.sum(c.described), 0),
        func.coalesce(func.sum(c.failed), 0),
        func.coalesce(func.sum(c.input_tokens), 0),
        func.coalesce(func.sum(c.output_tokens), 0),
        func.coalesce(func.avg(c.duration_ms), 0),
    ]


def _row(key, values) -> Row:
    n, err, img, ok, bad, inp, out, avg = values
    return Row(key, n, err or 0, img, ok, bad, inp, out, int(avg))


def _cost(model: str | None, inp: int, out: int, table) -> float | None:
    if model not in table:
        return None
    pin, pout = table[model]
    return (inp * pin + out * pout) / 1_000_000


def usage_report(days: int, now: datetime | None = None) -> Report:
    now = now or datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    c = Conversion
    where = c.created_at >= since
    table = prices()
    day = func.date(c.created_at)
    with db.session() as s:
        total = _row((), s.execute(select(*_cols()).where(where)).one())
        by_cm = [
            _row((r[0] or "—", r[1] or "без LLM"), r[2:])
            for r in s.execute(
                select(c.client, c.model, *_cols())
                .where(where)
                .group_by(c.client, c.model)
                .order_by(func.coalesce(func.sum(c.input_tokens), 0).desc(), func.count().desc())
            )
        ]
        # стоимость по дням считаем по моделям, потом складываем
        per_day_model = s.execute(
            select(
                day,
                c.model,
                func.coalesce(func.sum(c.input_tokens), 0),
                func.coalesce(func.sum(c.output_tokens), 0),
            )
            .where(where)
            .group_by(day, c.model)
        ).all()
        by_day = [
            _row((str(r[0]),), r[1:])
            for r in s.execute(
                select(day, *_cols()).where(where).group_by(day).order_by(day.desc())
            )
        ]
    if table:
        for r in by_cm:
            r.cost = _cost(r.key[1], r.input_tokens, r.output_tokens, table)
        costs: dict[str, float] = {}
        for d, model, inp, out in per_day_model:
            cost = _cost(model, inp, out, table)
            if cost is not None:
                costs[str(d)] = costs.get(str(d), 0) + cost
        for r in by_day:
            r.cost = costs.get(r.key[0])
        total.cost = sum(r.cost or 0 for r in by_cm)
    return Report(days, total, by_cm, by_day, bool(table))


class UsageView(BaseView):
    name = "Расход"
    icon = "fa-solid fa-chart-column"

    @expose("/usage", methods=["GET"])
    async def usage(self, request: Request):
        try:
            days = int(request.query_params.get("days", 30))
        except ValueError:
            days = 30
        days = days if days in PERIODS else 30
        report = await asyncio.to_thread(usage_report, days)
        return await self.templates.TemplateResponse(
            request, "usage.html", context={"r": report, "periods": PERIODS}
        )
