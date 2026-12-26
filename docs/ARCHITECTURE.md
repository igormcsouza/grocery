# Architecture decisions

Source of truth for architecture. Each decision: date, status, decision, reason, alternatives. Replaced decisions stay, marked **superseded**. The app ran as a small household service and was later merged into a personal finance app. Nothing here is deployed; `infra/` is a skeleton showing how to deploy it yourself.

Status: `proposed` (untested, phase 0 must prove it), `accepted`, `superseded`.

## ADR-001 Single FastAPI app for web API and remote MCP
- **Date:** 2026-12-01 · **Status:** accepted
- **Decision:** One FastAPI app on Lambda serves `/api/*`, `/mcp`, `/oauth/*`, `/.well-known/*`. An OpenID Connect provider identifies people; MCP uses the app's own OAuth 2.1 server.
- **Reason:** Reuses a working pattern; one deploy unit; web page and chat share the same item logic.
- **Alternatives:** Separate MCP service (more infra, duplicated auth).

## ADR-002 Stack: static Next.js + S3/CloudFront, API Gateway + Lambda, DynamoDB, CDK (Python)
- **Date:** 2026-12-01 · **Status:** accepted
- **Decision:** One region, chosen at deploy time; a `us-east-1` stack only if the CloudFront certificate needs it (a custom domain).
- **Reason:** Cheapest for a household.
- **Alternatives:** SSR Next.js (runtime cost), containers/Fargate (idle cost).

## ADR-003 Deploy by hand with CDK, configured by context
- **Date:** 2026-12-26 · **Status:** accepted
- **Decision:** `infra/` holds the stacks and no account, domain or identity-provider values: everything specific comes from CDK context (README "Deploy it yourself"). CI runs tests only and holds no cloud credentials.
- **Reason:** A public repository should not carry, or be able to reach, anyone's cloud account.

## ADR-004 One DynamoDB record per list item, single table
- **Date:** 2026-12-01 · **Status:** accepted
- **Decision:** Partition `HOUSEHOLD#id`; sort keys `MEMBER#`, `PRODUCT#`, `ALIAS#`, `ITEM#`, `TRIP#`, `RECEIPT#`, `PRICE#product#date#id`; `USER#sub` points to the household. Money is integer centavos, quantities decimals. Items carry a `version` and deleted flag.
- **Reason:** One person's change never overwrites the whole list; per-item merge supports offline sync.
- **Alternatives:** One list document per household (last-write-wins loses edits).

## ADR-005 Household derived from token, never from tool input
- **Date:** 2026-12-01 · **Status:** accepted
- **Decision:** Identity provider `sub` → one household. No MCP tool or API accepts a household ID.
- **Reason:** Makes cross-household access structurally impossible.

## ADR-006 Prices: household receipts, then web quote, then "sem preço"
- **Date:** 2026-12-01 · **Status:** accepted
- **Decision:** Median and low–high of last 5 comparable receipt purchases; else a model-searched web quote labelled "web" with date; else excluded and counted. Compare only compatible units: `un`, `pacote` and `caixa` count as the same kind (receipts say UN for anything sold by the piece); weights and volumes only match themselves.
- **Alternatives:** Server-side LLM or scraping (rejected: server needs no LLM).

## ADR-007 Receipt import: access key or QR to SEFAZ-CE, photo fallback
- **Date:** 2026-12-01 · **Status:** accepted for the parsing; reachability from Lambda is a phase 0 test
- **Decision:** the SEFAZ-CE consult page is an AngularJS shell; the data comes from `POST http://nfce.sefaz.ce.gov.br/nfce/api/notasFiscal/qrcodev3/` with `{chave_acesso, versao_qrcode: "3", tipo_ambiente: "1"}` (QR v2 adds the CSC id and hash, and uses `/qrcodev2/`). The reply is JSON with an HTML fragment (`xml`) whose `tabResult` rows `parse` reads; errors come as `{"erro": ...}`. So **the 44-digit access key printed on the receipt is enough** (`import_receipt_qr` accepts it or the QR address); no QR scan, hash or captcha is needed. Guards: exact host and API path, production environment only, no redirects, time, size and rate limits, escaped text. The consumer block and raw HTML are discarded; photos are not stored. The photo path (`submit_receipt_lines`) stays as the fallback.
- **Verified:** against a real receipt: all lines parsed, line sums equal the receipt total. The real receipt is not committed; tests use a synthetic fixture with the same structure.
- **Limits:** the service answers plain HTTP only (HTTPS refuses connections), so line totals are cross-checked and the user reviews before closing. The payable total is the `totalNumb txtMax` span; the other `totalNumb` spans are item count, payments and taxes. Not yet verified: that SEFAZ-CE answers requests coming from AWS Lambda.

## ADR-008 Offline: PWA with per-operation queue
- **Date:** 2026-12-01 · **Status:** proposed (phase 0 tests on household phones)
- **Decision:** Cache app + active list in IndexedDB. Each tick is a locally stored operation with a unique ID, synced when online; idempotent. Merge per item; ask the shopper on tick-vs-remove/quantity conflicts. Keep queue across login expiry. In-chat checklist needs a connection.
- **Alternatives:** Full CRDT (overkill).

## ADR-009 Server has no LLM
- **Date:** 2026-12-01 · **Status:** accepted
- **Decision:** The chat model handles language, web search and photo reading; the server validates, stores and calculates.
- **Reason:** Cost and simplicity.

## ADR-010 The web page is a small static PWA without a framework
- **Date:** 2026-12-01 · **Status:** superseded by ADR-014 · **Supersedes:** the "static Next.js" part of ADR-002
- **Decision:** `web/` is plain HTML/JS/CSS (ES modules, no build step), deployed to S3 behind CloudFront. Checklist, item editing, offline tick queue (IndexedDB) and the MCP consent/connections page are a few hundred lines.
- **Reason:** One screen, no routing or SSR needs; no build chain to maintain or to run in CI. Same hosting as planned.
- **Alternatives:** Next.js static export (heavier; revisit if the UI grows).

## ADR-011 FastMCP with the app's own OAuth
- **Date:** 2026-12-01 · **Status:** accepted
- **Decision:** FastMCP 4 serves `/mcp` (stateless, JSON responses). Bearer tokens are issued by the app's OAuth 2.1 server (dynamic client registration, PKCE, 1-hour access tokens, rotating 30-day refresh tokens, hashed storage). The user approves on `/connect/` while signed in through the identity provider. Redirect URIs: Claude callbacks, ChatGPT `connector_platform_oauth_redirect`, and the exact shape `https://chatgpt.com/connector/oauth/{id}`; Gemini's six Google-hosted callbacks (`https://oauth-redirect[-sandbox|-test].googleusercontent.com/[ra]/user_bound_custom-mcp-<24 hex>`, so a client may register six URIs); and loopback callbacks for native clients.
- **Reason:** Every tool resolves the household from the approver's `sub` (ADR-005).
- **Status:** the in-chat checklist is built (ADR-016) and Claude's connection works. Still untested: ChatGPT and Gemini (hosted sign-in address now allowed), phone use and mobile rendering of the card.

## ADR-012 Sign-in is any OpenID Connect provider, configured by variables
- **Date:** 2026-12-01 · **Status:** accepted
- **Decision:** The API validates the provider's ID token (`JWKS_URL`, `JWT_ISSUER`, `JWT_AUDIENCE`); the web page signs in with authorization code + PKCE using `/config.json` (`issuer`, `clientId`, optional `logoutUrl`), written at deploy time so changing provider needs no rebuild. Without them the API answers 503 "sign-in is not configured" and `config.json` is empty, so nothing guesses an identity. `ENV=local` mints dev tokens (never mounted in AWS).
- **Household:** the first sign-in of an unknown `sub` creates a household of one; others join with a one-day invite code (`/api/household/invite`, `/join`), allowed only while the joiner's own household is empty.

## ADR-013 Idempotency and offline conflicts
- **Date:** 2026-12-01 · **Status:** accepted
- **Decision:** `add_items` derives item ids from `operation_id`, so a retry never duplicates. Ticks are idempotent sets. Item edits are conditional on `version`. A tick on a removed item, or on one whose quantity/unit changed since the phone last saw it (`base_qty_rev`), is returned as a conflict for the shopper. Receipt imports are keyed by the 44-digit access key (QR) or a content hash (photo); closing an applied receipt returns the stored trip.

## ADR-014 Web: Next.js static export, Tailwind 4, design tokens
- **Date:** 2026-12-01 · **Status:** accepted · **Supersedes:** ADR-010
- **Decision:** `frontend/` is Next.js (App Router, `output: "export"`, `trailingSlash`) with Tailwind 4 on CSS design tokens, shadcn-style primitives over Radix, Lucide icons, next-themes, Geist. Deployed to S3 behind CloudFront (`frontend/out`). Sign-in uses `oidc-client-ts` against the configured provider (ADR-012). The offline queue and cached list use IndexedDB (`idb-keyval`); the page works offline through a small service worker (production only).
- **Reason:** Accessible primitives and theming without a server runtime; same hosting as before.
- **Tests:** vitest at 100% coverage; the CI build runs `npm run build` before `cdk synth` and deploy.

## ADR-015 Deleting is real
- **Date:** 2026-12-01 · **Status:** accepted · **Amends:** ADR-004 (the `deleted` flag)
- **Decision:** `remove_items` deletes the item record; its product and aliases go too unless a purchase history or another listed item still needs them, so an item added and then removed leaves nothing behind. A tick on a removed item still reports a conflict (`removed`). `delete_trip` removes a closed trip, its receipt and the prices/purchases it recorded (they carry `trip_id`); `delete_receipt` removes an unused receipt; `reset_household` erases everything except members and needs the exact phrase `APAGAR TUDO`. All are scoped to the caller's household (API: `DELETE /api/trips/{id}`, `DELETE /api/receipts/{key}`, `POST /api/household/reset`; MCP tools carry `destructiveHint`).
- **Reason:** the owner wants to try things and clean up; a soft-delete flag kept clutter and polluted estimates and suggestions. Purchase records made before this change have no `trip_id`, so only `reset_household` clears them.

## ADR-016 The checklist lives in the chat: an MCP App, with the web page as fallback
- **Date:** 2026-12-01 · **Status:** accepted (rendering in each client is a phase 0 test: Claude first, then ChatGPT and Gemini)
- **Decision:** `show_checklist` is an MCP App tool (`_meta.ui.resourceUri = ui://grocery/checklist.html`, MIME `text/html;profile=mcp-app`). The resource is one self-contained HTML document (design tokens inlined, no external requests) that speaks the MCP Apps postMessage protocol (`ui/initialize`, `ui/notifications/tool-result`, `tools/call`, `ui/notifications/size-changed`). It ticks, adds (as extras), edits and removes items by calling this server's own tools, shows salvando / salvo / não salvo with a retry that reuses the operation id, and offers undo on removal. The tool also returns plain text plus the web link for clients that cannot render it, and tells the model not to repeat the list.
- **Reason:** the owner wants to manage the list without leaving the chat; the page is only a fallback.
- **Robustness:** the app never relies on native form submit (hosts may sandbox without `allow-forms`); it saves through explicit button and Enter handlers.
- **Local testing:** with `ENV=local`, `/dev/host` is a tiny MCP Apps host that runs the real tools as a fixed dev user; Playwright drives it (desktop and mobile, axe). It is never mounted in AWS.
- **Limit:** it needs a connection, so shoppers who need offline ticks use the PWA.

## ADR-017 Sharing, closing a trip and spending are first-class on the web and in chat
- **Date:** 2026-12-01 · **Status:** accepted
- **Sharing:** `invite_member` / `join_household` (MCP) and the account menu on the web (invite code, join, member count). A new account gets a household of one; joining is allowed only while it is empty. The `sub` always resolves the household, never an input.
- **Closing a trip:** the web has `/trip/`: access key, QR scan (BarcodeDetector where the browser has it) or no receipt; review of the parsed lines; mismatch questions (mark bought, confirm, untick); leftovers (keep, remove, keep all); then "Esqueceu algo?". A receipt typed while offline is saved on the phone (IndexedDB) and imported on request. In chat the model drives the same tools, and the card's "Fechar compra" asks Claude to start it (`ui/message`).
- **"Esqueceu algo?" is saved:** `answer_forgot` stores the answer on the trip (an empty list means "nothing") and puts forgotten items on the list; `get_spending` and `/spending/` count "nothing / something / unanswered", which is the measure of success.
- **Conflicts are questions:** a tick made against a removed item or a changed quantity is never dropped silently. The web asks (add back / leave removed; tick anyway / leave) and the chat card warns ("Item mudou") instead of saying "Salvo".
- **Estimates:** a price found in a different but compatible unit (`un`/`pacote`/`caixa`) is shown as "≈"; ranges and the date of web quotes are shown. Package sizes are still not compared (no size data on products yet).
- **Add operation ids** now derive from the operation and the item name, so a retry is idempotent but a different item added with a stale operation id is never swallowed.
- **Redirects:** besides Claude, ChatGPT and Gemini's Google-hosted callbacks (ADR-011), loopback callbacks (`http://localhost|127.0.0.1|[::1]:PORT/callback` or `/oauth/callback`) are allowed for native clients such as the Gemini CLI.

## ADR-018 Answers that must be explicit: "not bought", and offline receipts that sync by themselves
- **Date:** 2026-12-01 · **Status:** accepted
- **"Not bought":** an unticked item that appears on the receipt now has two answers, `bought_item_ids` or `not_bought_item_ids` (web radios; the same arguments on the `close_trip` tool). Unchecking a box is not an answer, so the question never loops.
- **Offline receipts:** a receipt key typed or scanned offline is saved on the phone and imported automatically (on load and on the `online` event, app-wide, one run at a time). It leaves the phone only after the server has it; one the service rejects is dropped and reported; anything else (no signal, signed out) stays. Imported receipts are listed on `/trip/` ("Notas já importadas") and by `list_receipts`, so a receipt imported offline-then-online can be used later.
- **Add back after a conflict:** a removed item the shopper ticked offline is re-added with its quantity, unit, typed price, extra flag and tick.
- **Still open:** package sizes are not compared; `un`/`pacote`/`caixa` stay interchangeable with a "≈" mark.

## ADR-019 A saved copy is never shown as current
- **Date:** 2026-12-01 · **Status:** accepted
- **Decision:** the page keeps the last list on the phone for offline use. Whenever that copy is what is on screen (signed out, or no connection) a banner says so ("Sua sessão expirou..." with an Entrar button, or "Sem conexão..."), and a successful refresh replaces it and clears the banner. An expired ID token is renewed silently with the refresh token (30 days) before the person is treated as signed out, so a phone reopened hours later does not need a new login.
- **Reason:** after a household reset the owner still saw the old list with no hint that it was a saved copy.

## ADR-020 The model is told to show the card
- **Date:** 2026-12-01 · **Status:** accepted
- **Decision:** on a phone, asking for "the list" made Claude call `get_list` and paste text. The server instructions now say: to show the list (or what is missing, or the cart) call `show_checklist` and never retype it; `get_list` is described as data for the model only ("does NOT display anything"), and `show_checklist` says "ALWAYS use this when the user asks to see... the list". The card layout is: one rounded card, title with "n de m", checkbox and name on the left and the price on the right, a footer with "No carrinho" and "Estimado", small section labels, the sync status and the breakdown (list, extras, items without a price) as a muted note, and the add / close-trip actions below.
- **How it renders:** Claude does not draw it natively: it fetches the `ui://` HTML resource and shows it in a sandboxed iframe, with the app talking to the server's tools through the host (MCP Apps).

## ADR-021 The card never depends on guessing the chat's theme
- **Date:** 2026-12-01 · **Status:** accepted · **Amends:** ADR-020 (the "no background of its own" idea was dropped)
- **Decision:** the card has its own surface and takes its colors from the CSS variables Claude sends in the host context (`--color-text-primary`, `--color-text-secondary`, `--color-background-primary/secondary`, `--color-border-primary`), falling back to the design tokens (light/dark from `hostContext.theme`, else the OS). A fully transparent card made the text color depend on a theme guess and could put dark text on a dark chat.
- **Incident:** a bulk color rename made the variable definitions refer to themselves (`--c-fg: var(..., var(--c-fg))`), which is invalid and left the text black. It is now covered by a test that asserts the definitions and an e2e that measures contrast (>= 4.5 for names, >= 3 for muted text) in dark and light, with and without the host's variables.

## ADR-022 Showing the list: native Markdown first, the card on request
- **Date:** 2026-12-01 · **Status:** accepted · **Amends:** ADR-016/020 (the card is no longer the default)
- **Decision:** `show_list` returns the list already formatted as Markdown (`markdown`, also as the tool's text content): a bold title with "n de m marcados", bold section names, one line per item with `☐` / `☑ ~~struck~~`, quantity, unit and price in pt-BR, a footer with the cart and estimated totals, and muted notes (list/extras split, items without a price, suggestions). The server instructions and the tool description tell the model to reply with that text exactly as given, so Claude renders it natively in its own fonts and theme: nothing to sandbox, no theme guessing. Changes are made by telling Claude (tick, add, remove) and then showing the updated list. `show_checklist` (the interactive card) stays for an explicit "tappable checklist" request, and `get_list` is described as data only.
- **Reason:** in the real Claude app the card did not match the chat (frame, colors, background) and was hard to verify without the host; text is the only thing a connector can have Claude render natively. The cost is no tap-to-tick inside the chat.

## ADR-023 The list is drawn by Claude's own visuals from our data and instructions
- **Date:** 2026-12-02 · **Status:** accepted · **Supersedes:** ADR-022 (Markdown stays as the fallback) and makes the MCP App card (ADR-016/021) a non-default option
- **Decision:** a connector cannot make Claude render anything natively, but its tool result can tell Claude what to do, and Claude's built-in visual tool draws interactive checklists. `show_list` therefore returns, in Portuguese, instructions for the model, a ready-made HTML widget with the list embedded as JSON (`backend/app/mcp/ui/widget.html`, escaped so an item name can never close the script tag), and the Markdown list as a fallback for clients without a visual tool. The widget ticks, shows the running totals, adds items (optionally as "já no carrinho" extras) and, on "Salvar alterações", calls `sendPrompt` with one readable message plus a `dados:` JSON line (`check` map of id to true/false, `add` list). The server instructions tell Claude to apply that message with `set_checked` and `add_items`, confirm in one sentence and not redraw.
- **Limits, stated honestly:** the server can ask but not force, so Claude may decide not to draw it (then the Markdown is used); the widget has no network and cannot call this server, so nothing is stored until the save message is applied (one extra model turn per save); it needs a client with a visual tool (the Claude app has one).
- **Testing:** `/dev/widget` (ENV=local) renders the widget with Claude's sandbox CSS variables (light and dark) and a `sendPrompt` stub; Playwright taps through it, checks the saved message, applies it through the real tools and measures contrast. Server tests check the instruction text, the escaping and the fallback.

## ADR-024 Test pyramid and model-neutral text (2026-12-02)
- **Status:** accepted
- **Tests:** unit and API-level integration tests (real FastAPI app on an emulated DynamoDB, the full OAuth flow and MCP over HTTP) at 100% coverage; browser e2e on the whole stack in docker compose (desktop and phone, axe) as a CI job. Not covered: a real AWS DynamoDB, a live SEFAZ contract test (the layout was verified once by hand against a real receipt), a real identity provider, real chat clients.
- **Model neutrality:** nothing the model reads (server instructions, tool descriptions, `show_list` result) names a vendor; the widget falls back to showing the message to copy when the client has no `sendPrompt`, and to Markdown when it has no visual tool. A test fails if "Claude", "ChatGPT" or "Gemini" appears in the model-facing text.

## ADR-025 Backend split into domain packages (2026-12-02)
- **Status:** accepted · **Amends:** ADR-001
- **Decision:** `backend/app` is domain packages, as in zhanymkanov/fastapi-best-practices, with no behavior change (same endpoints, same tool names, same stored data):
  - `core/`: `config` (pydantic-settings, env only), `exceptions` (`DomainError` subclasses carry their HTTP status), `problem` (RFC 9457 handlers), `logging` (JSON lines, request id), `security` (the one JWT dependency), `db` (`Store` and the household-scoped `Household`: query/get/put/delete only), `money` (centavos and quantity parsing).
  - Domains, each with `router`, `schemas` (Pydantic request and `response_model`s), `service` (functions that take the household first) and, where needed, `dependencies`, `constants`, `exceptions`: `households`, `items` (also `products`, `totals`, `suggestions`), `prices`, `receipts` (also the SEFAZ `client` and the `parser`), `trips` (close flow, "Esqueceu algo?", spending), `oauth` (the app's own OAuth server), `mcp` (FastMCP tools, Markdown/widget rendering, the `ui/` assets). `dev/` holds the ENV=local helpers (token minting, MCP Apps host, table bootstrap).
  - `households.dependencies.current_household` is the single household-scoped dependency: the household comes from the token's `sub`, no router or MCP tool takes a household id (ADR-005 unchanged). Services depend downwards only (`trips` -> `receipts`/`items`/`prices`; `items` -> `prices`; nobody imports a router).
  - Item, update, tick and receipt-line specs are Pydantic models instead of `dict[str, Any]`. Quantities and prices stay loosely typed in the schema and are checked by the service, so a bad value is still a 400 with its reason, not a 422.
- **Errors:** every error the API raises is `application/problem+json` (`type`, `title`, `status`, `detail`, `instance`): one handler for domain exceptions, one for request validation (422, `errors` with `loc` and `msg`, the input is never echoed), plus the framework's HTTP errors and a catch-all that logs and answers a generic 500. The web page keeps working because `detail` is still a string. The OAuth protocol endpoints keep the RFC 6749 shape (`error`, `error_description`) and their own `no-store` headers.
- **Logs:** JSON lines to stdout, one per request (method, route template, status, duration, `request_id`), the id also returned as `X-Request-ID`; no query string, headers or bodies.
- **Docs:** `/docs`, `/redoc` and `/openapi.json` exist only with `ENV=local`; `/healthz` and `/api/health` stay.
- **Paths NOT changed:** a stricter REST naming with an `/api/v1` prefix (`/items/check`, `/trips/close`...) and `201 + Location` on create are **not** done here: they would change every caller (web page, offline queue, e2e, CloudFront behaviors) and the stored offline operations of installed PWAs. That is a separate, deliberate change; until then the paths in the tests are the contract.
- **Tests:** mirror the packages (`tests/<domain>/test_service.py`, `test_router.py`), still 100% coverage.

## ADR-026 Connected apps: a known client, its own scope, one grant per household (2026-12-04)
- **Status:** accepted · **Amends:** ADR-011 (a second kind of client) · the finance app pulls a monthly total rather than being sent each trip, so nothing is written twice.
- **Client:** The personal finance app is not dynamically registered. It is the public client `finance-app`, whose single redirect URI is the deploy variable `FINANCE_APP_REDIRECT_URI` (matched exactly; https only, no query, fragment or userinfo). Unset or malformed, the client does not exist. The registration matchers are unchanged, so no registered client can use that callback.
- **Scopes:** every code, token and grant carries one scope. `finance-app` may only ask for `grocery:spending.read`; registered clients only for `grocery:mcp`. `verify` requires the caller to name the scope it accepts: `/mcp` takes `grocery:mcp`, and `oauth.dependencies.spending_household` (for the spending endpoint) takes `grocery:spending.read`. The web and item API accept only the identity provider's sign-in tokens, so neither opens them. The new scope is not listed in `scopes_supported`, because chat clients ask for everything advertised. Records made before this change have no scope and count as `grocery:mcp`.
- **Household binding:** the grant stores the household it was approved for. On every use the approver's current household must still be that one; otherwise the grant is revoked, so it never follows someone who joins another household. The household still comes only from the token (ADR-005).
- **One per household:** `MCPLINK#{household}` names the grant. It is written in the same DynamoDB transaction as the grant, conditional on being absent or still pointing at the dead grant just read, and only the named grant works. It is outside the household partition so a household reset does not drop it. A second approval sees "Já conectado a outro workspace"; cancelling it returns `error=access_denied&error_description=household_already_connected`, and a code that loses the race gets `invalid_grant` with the same description.
- **Who can revoke:** the grant is the household's, so every member sees it under "Apps conectados" and can disconnect it. Chat connections stay private to each user.
- **Tokens:** unchanged from ADR-011 (PKCE S256, 60-second single-use codes, 1-hour access tokens, rotating 30-day refresh tokens, reuse revokes the grant). Revocation now wins a race with a refresh, and reads are strongly consistent.
- **Revocation by the client (2026-12-05):** `POST /oauth/revoke` (RFC 7009; form encoded, public client, `client_id`; advertised as `revocation_endpoint`). Any access or refresh token of the calling client, rotated ones included, revokes the whole grant and so frees the household. Unknown tokens answer 200 and change nothing; another client's token is refused with `invalid_grant` and stays valid. It serves registered chat clients too.
- **Framing:** CloudFront adds AWS's managed security headers, so other sites cannot frame the consent page.
- **Alternatives:** dynamic registration with an allow-listed callback (anyone could register it under any name); a client secret (another secret to store and rotate; PKCE plus an exact https callback already binds the code to that app's backend).
- **Limits:** Grocery cannot tell the other app's accounts apart; it relies on that app binding `state` to the user who started the connection. Disconnecting inside the finance app frees the household only if it calls `/oauth/revoke`; otherwise disconnect it in Grocery too, or it lapses 30 days after the last refresh.

## ADR-027 Monthly spending for connected apps: purchase date, payment split, a change counter (2026-12-05)
- **Status:** accepted for the endpoint and counter; the receipt date and payment parsing is `proposed` until checked against a real receipt
- **Endpoint:** `GET /connected/spending/monthly?month=YYYY-MM`, or `?from=YYYY-MM&to=YYYY-MM` (at most 36 months). Only a `grocery:spending.read` token opens it (ADR-026) and the household is the grant's. One month answers `{month, total_paid, paid_cash, paid_credit, trips, trips_without_total, last_purchase_on, spending_version, updated_at}`; a range answers `{from, to, months: [that object...], spending_version, updated_at}`. A malformed or mixed query is a 422 problem+json. Totals only: no trips, markets or items. CloudFront gets a `/connected/*` behavior (no caching).
- **One sum:** `trips.service` sums spending in one function, used by `/api/spending`, the `get_spending` tool and this endpoint, from the trips on every call. Nothing is cached.
- **Purchase date:** a trip belongs to the month of `purchased_on`: the emission date printed on the receipt (`dhEmi`), else the day it was closed. A date after the import day is discarded. The printed date is local Ceará time, the same offset as America/Sao_Paulo (no daylight saving since 2019), so months are plain date prefixes.
- **Payment split:** `total_paid = paid_cash + paid_credit` (cash = debit, Pix, cash). There are only two buckets: the parser reads the payment rows (`tPag`) and whatever is not a credit card (vouchers, store credit, "outros" included) counts as cash. No rows, a garbled amount or rows that do not cover the total make the payment unknown. Closing never blocks on it: unknown counts as `paid_cash` (the safe side for a client that counts cash out) and `close_trip` returns `ask_payment`; the answer goes to `set_trip_payment` / `PUT /api/trips/{id}/payment`, or is passed as `paid_credit` when closing.
- **`spending_version`:** a per-household counter (record `SPENDING`), bumped in the same DynamoDB transaction as a trip close, trip delete, payment change, receipt import or receipt delete; a household reset keeps it and bumps it. `updated_at` is for display. It is read before the trips, with consistent reads, so a concurrent change shows up at the next call at the latest. Any new way of changing a trip's total or date must go through `Household.write_spending`.
- **Old trips:** no backfill. A trip without `purchased_on` reads as bought on `closed_at`, one without a split as all `paid_cash`; a household that never changed since reports version 0 and `updated_at: null`.
- **Not verified:** the repository has no real receipt, and its original sample carries neither the emission line nor payment rows. The parser follows the national NFC-e page layout (`Emissão: dd/mm/yyyy`, `label.tx` payment rows) with synthetic tests. If SEFAZ-CE prints something else, the effect is the fallback above, not a wrong number. Photo receipts carry neither.

## ADR-028 Open-list forecast for connected apps (2026-12-11)
- **Status:** accepted
- **Endpoint:** `GET /connected/spending/forecast`, same `grocery:spending.read` token and household as ADR-027, `Cache-Control: no-store`. Answers `{estimate, items, items_without_price, spending_version, updated_at}`; money is integer centavos. No item names, prices or sections leave the household.
- **Rules:** `items.service.forecast` runs the existing list `totals` over the live items that are not ticked and not extras (an extra is bought on the spot, a ticked item is already in the cart). Prices are the list's own (typed, else the receipt median, else the web quote): no new pricing rule. Unpriced items are left out of `estimate` and counted in `items_without_price`, so the client can show it as partial.
- **Version:** the same `spending_version` as ADR-027, now also bumped by every item add, edit, remove and tick, and by a saved web price quote (`Household.touch_spending`, after the write). A monthly reader sees extra bumps when the list changes; it just refetches. Receipt, trip and reset changes already bump it. The bump is a separate write from the item change, so a crash between them hides that one change until the next bump.
