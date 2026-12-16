# docx2md

[![CI](https://github.com/a-moiseev/docx2md/actions/workflows/ci.yml/badge.svg)](https://github.com/a-moiseev/docx2md/actions/workflows/ci.yml)

An HTTP service that turns a Word document (`.docx`) into Markdown for an LLM agent. Images are
described by a vision model (Claude or GPT), so the agent can work with screenshots, diagrams and
tables that exist only as pictures.

It was built for Russian-language technical specifications, so captions such as «Рис. 1» are
recognized along with English ones. Everything the service writes itself is in English: API
errors, warnings, Markdown markers and image descriptions (text in images is quoted as is).

- Text, tables, reviewer comments, tracked changes, highlight colors and embedded docx/xlsx
  files, via pandoc and a few docx/Lua passes around it.
- Formatting the agent does not need (column widths, alignment, image sizes, empty lists,
  frame tables, the table of contents) is removed to save tokens.
- Images are described with context from the document: section heading, nearby paragraphs, caption.
- Hardened against untrusted input: zip and Pillow bombs, pandoc sandbox and memory limit,
  upload size limit, a bounded conversion queue.
- Bearer-token access, a request journal (metadata only, never document text) and an admin panel
  with usage, tokens and versioned prompts.

Stack: Python 3.12, FastAPI, pandoc 3.14, SQLAlchemy + Alembic, sqladmin.

## How it works

1. Before pandoc, the docx is patched: embedded OLE documents are replaced with markers and
   extracted, the Word table of contents is removed, and highlight colors are wrapped in markers.
2. pandoc converts the docx to GitHub Flavored Markdown with two Lua filters: reviewer comments
   become readable notes (`[💬 Author, date: text]`), and formatting is cleaned up.
3. Markers become `<mark data-color="…">` and references to embedded documents, which are
   converted recursively (docx) or as tables (xlsx) and appended as sections.
4. Images in the final Markdown are prepared (format, size, duplicates by sha256), described by
   the LLM in parallel, and replaced with `[🖼 Figure N]` markers; each description is inserted
   as a quote under the image, or in a section at the end for images inside tables.

## API

`POST /v1/convert`, `multipart/form-data`, with `Authorization: Bearer <token>`:

| Field | Required | Default | Description |
|---|---|---|---|
| `file` | yes | | `.docx`, up to 50 MB |
| `describe_images` | no | `true` | describe images with an LLM |
| `provider` | no | `anthropic` | `anthropic` or `openai` |
| `model` | no | `claude-haiku-5-5` / `gpt-6-luna` | any vision model of the provider |

```bash
curl -H "Authorization: Bearer $TOKEN" -H "X-Request-ID: job-123" \
     -F file=@spec.docx http://localhost:8000/v1/convert
```

Response:

```json
{
  "markdown": "# ...",
  "warnings": ["figure 3 (media/image3.emf): format not supported (EMF/WMF or a corrupted file)"],
  "images": [{"index": 1, "src": "media/image1.png", "description": "**Type:** ..."}],
  "usage": {"provider": "anthropic", "model": "claude-haiku-5-5", "input_tokens": 1234,
            "output_tokens": 567, "described": 1, "failed": 0},
  "prompt_version": "describe_image.v1"
}
```

`X-Request-ID` is optional; it goes to the logs and the journal and is returned in the response.
A failure to describe one image does not fail the request: it is reported in `warnings`.

| Status | Meaning |
|---|---|
| 400 | unknown provider |
| 401 | missing or invalid token |
| 411 | no `Content-Length` (chunked uploads are not accepted) |
| 413 | file over the limit, or the document looks like a zip bomb |
| 415 | not a `.docx` |
| 422 | broken file, pandoc error, invalid form |
| 503 | the provider's API key is not set, the service is busy (`Retry-After: 10`), or the DB is unavailable during authorization |
| 504 | pandoc timed out |

`GET /health` returns `{"status": "ok"}`. Swagger UI at `/docs` is enabled with `ENABLE_DOCS=1`.

## Admin panel

`/admin` offers:

- **Request journal**: metadata only (client, file name, status, timings, tokens, warnings).
- **Usage**: requests, errors, images, tokens and cost by client, model and day.
  Prices come from `LLM_PRICES='{"claude-haiku-5-5": [input, output]}'`, $ per 1M tokens.
- **API tokens**: issue (the token is shown once, only its hash is stored), revoke, last use.
- **Prompt versions** for image descriptions: a new version starts from the main one, a version's
  text never changes, and "Make main" switches what new requests use. The version is returned
  as `prompt_version`, so results can be compared.

Login is by username and password from `admin.json` (`ADMIN_FILE`, default
`/run/secrets/docx2md/admin.json`):

```json
{"secret_key": "<openssl rand -hex 32>", "users": {"admin": "<hash>"}}
```

Make a password hash with `python -m app.admin.passwd`. Behind HTTPS set `ADMIN_COOKIE_SECURE=1`.
The admin panel UI is in Russian.

## Run

```bash
docker build -t docx2md .
docker run --rm -p 8000:8000 -e ANTHROPIC_API_KEY=... \
  -v ./admin.json:/run/secrets/docx2md/admin.json:ro docx2md
```

The image downloads pandoc from GitHub at build time and runs as user `app` (uid 1000) on port
8000. Database migrations run at container start. Then sign in to `/admin` and issue a token.

## Configuration

| Variable | Default | Description |
|---|---|---|
| `DATABASE_URL` | sqlite in `/data` | for Postgres: `postgresql+psycopg://user:password@host:5432/docx2md` |
| `ANTHROPIC_API_KEY` | | for `provider=anthropic` |
| `OPENAI_API_KEY` | | for `provider=openai` |
| `ANTHROPIC_MODEL`, `OPENAI_MODEL` | `claude-haiku-5-5`, `gpt-6-luna` | default models |
| `ADMIN_FILE` | `/run/secrets/docx2md/admin.json` | admin logins |
| `ADMIN_COOKIE_SECURE` | `0` | `1` behind HTTPS |
| `LLM_PRICES` | | model prices for the usage page |
| `ENABLE_DOCS` | `0` | `1` enables `/docs` and `/openapi.json` |
| `LOG_FORMAT` | `json` | `json` (ECS, for Kibana) or `text` |
| `LOG_LEVEL` | `INFO` | |
| `MAX_UPLOAD_MB` | `50` | upload size limit |
| `PANDOC_TIMEOUT` | `120` | seconds per document |
| `PANDOC_MAX_MEM` | `512m` | pandoc memory limit |
| `CONVERT_CONCURRENCY` | `4` | concurrent conversions per process |
| `CONVERT_QUEUE` | `16` | requests waiting for a slot; beyond that, 503 |
| `PANDOC_CONCURRENCY` | `2` | concurrent pandoc runs per process |
| `LLM_CONCURRENCY` | `6` | concurrent LLM requests per document |
| `LLM_GLOBAL_CONCURRENCY` | `12` | concurrent LLM requests per process |
| `MAX_IMAGES` | `200` | images described per document |

Other limits (zip bombs, image sizes) are in `app/settings.py` and rarely need changing.

## Development

```bash
uv sync                 # dependencies, Python 3.12
uv run pytest           # tests; some need pandoc on PATH
uv run ruff format .    # formatting
uv run ruff check .     # lint
uv run mypy .           # types
scripts/check.sh        # everything CI runs, locally (needs docker)
```

CI (GitHub Actions) runs ruff and mypy, scans the whole git history for secrets with
betterleaks, builds the image, runs the tests inside it, and fails on fixable HIGH/CRITICAL
vulnerabilities found by trivy. To run the same checks before every push:
`git config core.hooksPath .githooks`.

Real documents for regression tests go to `samples/` (not in git): the first run of
`tests/test_samples.py` writes `.expected.md` snapshots, and `UPDATE_SNAPSHOTS=1` refreshes them.
