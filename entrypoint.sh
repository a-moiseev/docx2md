#!/bin/bash
set -e

prepare() {
    # без pandoc сервис бесполезен — падаем сразу, а не на первом запросе
    command -v pandoc > /dev/null || { echo "pandoc not found" >&2; exit 1; }
    # без токенов сервис стартует, но на /v1/* отвечает 503 — предупреждаем в логе
    local tokens="${API_TOKENS_FILE:-/run/secrets/docx2md/tokens.json}"
    [ -r "$tokens" ] || echo "WARNING: нет файла токенов $tokens, /v1/* будет отвечать 503" >&2
}

prepare

exec "$@"
