#!/bin/bash
# The same checks as CI (.github/workflows/ci.yml), run locally: scripts/check.sh
# Also runs as a pre-push hook after: git config core.hooksPath .githooks
# Needs uv and docker. The image vulnerability scan only reports here; in CI it fails
# on HIGH/CRITICAL vulnerabilities that have a fix.
set -euo pipefail
cd "$(dirname "$0")/.."

BETTERLEAKS=ghcr.io/betterleaks/betterleaks:v2.0.2  # keep versions in sync with ci.yml
TRIVY=docker.io/aquasec/trivy:0.77.0
IMAGE=docx2md:check

step() { printf '\n== %s\n' "$*"; }

step "secrets in git history (betterleaks)"
docker run --rm -v "$PWD":/repo:ro -w /repo "$BETTERLEAKS" git --no-banner --redact -c .betterleaks.toml .

step "ruff format"
uv run --frozen ruff format --check .
step "ruff check"
uv run --frozen ruff check .
step "mypy"
uv run --frozen mypy .

step "docker build"
docker build -q -t "$IMAGE" . > /dev/null

step "pytest in the image (code from the repo, pandoc from the image)"
docker run --rm -v "$PWD":/src:ro -w /src --entrypoint uv \
  -e UV_PROJECT_ENVIRONMENT=/tmp/venv -e PYTHONDONTWRITEBYTECODE=1 \
  "$IMAGE" run --frozen pytest -q -p no:cacheprovider

step "image vulnerabilities, HIGH/CRITICAL with a fix (trivy, report only)"
docker run --rm -v /var/run/docker.sock:/var/run/docker.sock -v docx2md-trivy-cache:/root/.cache \
  "$TRIVY" image --disable-telemetry --no-progress --quiet \
  --scanners vuln --severity HIGH,CRITICAL --ignore-unfixed --exit-code 0 "$IMAGE"

printf '\nAll checks passed\n'
