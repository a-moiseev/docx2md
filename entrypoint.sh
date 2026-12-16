#!/bin/bash
set -e

prepare() {
    # the service is useless without pandoc: fail now, not on the first request
    command -v pandoc > /dev/null || { echo "pandoc not found" >&2; exit 1; }
    # migrate the DB to the latest revision. If two replicas start at once with a new migration,
    # one may fail with "table already exists": Kubernetes restarts it, and the schema is ready
    python -m app.db
}

prepare

exec "$@"
