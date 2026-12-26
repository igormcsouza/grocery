#!/usr/bin/env bash
# Lint + tests (backend, frontend, infra) + frontend build. Same checks CI runs.
set -euo pipefail
cd "$(dirname "$0")/.."
(cd backend && uv run ruff check . && uv run ruff format --check . && uv run pytest -q --cov)
(cd frontend && npm ci --silent && npm run lint && npx vitest run --coverage && npm run build)
(cd infra && uv run ruff check . && uv run ruff format --check . && uv run pytest -q --cov)
echo "all checks passed"
