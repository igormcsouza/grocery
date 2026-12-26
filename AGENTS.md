# Grocery MCP

Showcase repository: the app was merged into a personal finance app, and nothing here is deployed.

Household grocery list by chat (remote MCP), a checklist PWA for shopping, prices learned from receipts. FastAPI + FastMCP on Lambda, DynamoDB, Next.js static site. Decisions: `docs/ARCHITECTURE.md` (source of truth, update it in the same PR).

## Layout
- `backend/app`: domain packages (ADR-025). `core/` (env settings, problem+json errors, JSON logs with request id, JWT dependency, DynamoDB access, money), `households/` (the one `current_household` dependency), `items/` (list, products, totals, suggestions), `prices/`, `receipts/` (SEFAZ-CE client with its fetch guard, parser), `trips/` (close flow, forgot, payment split, spending, `/connected` monthly and forecast endpoints), `oauth/` (own OAuth server), `mcp/` (FastMCP tools, Markdown/widget rendering), `dev/` (ENV=local only). Each has `router.py`, `schemas.py`, `service.py` (functions taking the household first); tests mirror the packages in `backend/tests`.
- `backend/app/mcp/ui/checklist.html`: the in-chat checklist (MCP App, ADR-016); `tokens.css` there is generated like the frontend's. Try it locally at `/dev/host` (ENV=local).
- `frontend/`: Next.js static export (ADR-014). `app/theme.css` holds the design tokens; `components/ui` is vendored shadcn-style.

## Commands
- Full check (run before every push): `./scripts/check.sh` (ruff, pytest, vitest 100%, next build)
- Frontend dev: `cd frontend && NEXT_PUBLIC_API_BASE=http://localhost:31851 npm run dev` (port 31850; API on 31851)
- Backend tests: `cd backend && uv run pytest -q --cov`
- E2E (desktop + mobile, axe): `docker compose up --build --wait -d && cd frontend && PW_CHANNEL=chrome npm run e2e` (needs the compose stack; also a CI job)
- Account/trip e2e needs the compose stack (they reset the dev household through `/dev/tools`).
- Whole app locally: `docker compose up --build --wait` then http://localhost:31850 (api 31851, moto 31855)
- Infra: `cd infra && uv run pytest -q --cov`; `npx -y aws-cdk@2 synth` (offline, after `npm run build` in `frontend/`)

## Conventions
- No tool or endpoint accepts a household id: it always comes from the token's `sub`.
- OAuth tokens carry one scope; whoever calls `verify` names it. A `grocery:spending.read` token only opens `spending_household`.
- Money is integer centavos, quantities Decimal, items and units stored in pt-BR.
- Errors are RFC 9457 problem+json (raise a `core.exceptions` class, never `HTTPException`); `/docs` exists only with ENV=local.
- Spending is summed in one place (`trips.service`), never cached; any write that changes it goes through `Household.write_spending` so `spending_version` moves (ADR-027); list and price writes call `touch_spending` (ADR-028).
- Item writes are idempotent (`operation_id`) and conditional on `version`.

## Hard stops (ask the user first)
Deleting data, force push, publishing a release, deploying.

## Gotchas
- The SEFAZ-CE parser matches the national NFC-e layout and is NOT verified against a real receipt from Lambda (phase 0). Its emission date and payment rows were never checked against any real receipt (ADR-027).
- Without the `oidc_*` context values the deployed API answers 503 for sign-in.
