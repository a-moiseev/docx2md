#!/bin/bash
set -e

prepare() {
    # без pandoc сервис бесполезен — падаем сразу, а не на первом запросе
    command -v pandoc > /dev/null || { echo "pandoc not found" >&2; exit 1; }
    # миграции БД до последней версии. Если две реплики стартуют одновременно с новой миграцией,
    # одна может упасть на «таблица уже есть» — Kubernetes её перезапустит, схема уже готова
    python -m app.db
}

prepare

exec "$@"
