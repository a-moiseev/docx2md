#!/bin/bash
set -e

prepare() {
    # без pandoc сервис бесполезен — падаем сразу, а не на первом запросе
    command -v pandoc > /dev/null || { echo "pandoc not found" >&2; exit 1; }
}

prepare

exec "$@"
