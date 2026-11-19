FROM python:3.12-slim

ARG PANDOC_VERSION=3.14
ARG TARGETARCH

# pandoc из релиза GitHub: в Debian слишком старая версия
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && curl -fsSL -o /tmp/pandoc.deb \
       "https://github.com/jgm/pandoc/releases/download/${PANDOC_VERSION}/pandoc-${PANDOC_VERSION}-1-${TARGETARCH}.deb" \
    && apt-get install -y /tmp/pandoc.deb \
    && rm /tmp/pandoc.deb \
    && apt-get purge -y curl && apt-get autoremove -y \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.9.26 /uv /usr/local/bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_NO_CACHE=1 \
    UV_PROJECT_ENVIRONMENT=/python/venv

# виртуальное окружение; зависимости отдельным слоем, чтобы правка кода не пересобирала их
COPY pyproject.toml uv.lock ./
RUN uv venv /python/venv \
    && uv sync --frozen --no-dev --no-install-project

COPY app ./app
COPY entrypoint.sh /entrypoint.sh

# /data — для sqlite (в кластере сюда монтируется PVC или задаётся Postgres в DATABASE_URL)
RUN useradd --create-home --uid 1000 app && mkdir /data && chown app:app /data
USER app

ENV PATH="/python/venv/bin:$PATH" DATABASE_URL=sqlite:////data/docx2md.sqlite
EXPOSE 8000
ENTRYPOINT ["/entrypoint.sh"]
CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000"]
