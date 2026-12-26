<img src="brand/icon.svg" alt="" width="48" align="left">

# Grocery MCP

**A household grocery list you keep by chatting, shop from a checklist, and price from your own receipts.**

> **A showcase.** Grocery MCP ran as a small household app and has since been merged into a personal finance app, so there is no live service. The code stays here as an example of a complete remote MCP server: it runs on your machine with one command, and you can deploy your own copy.

The app's text (web pages, item names, instructions to the model) is in Brazilian Portuguese.

## What is worth looking at

The server has no LLM. The chat model handles language, web search and photo reading; the server validates, stores and calculates.

**MCP tools** ([`backend/app/mcp/server.py`](backend/app/mcp/server.py), FastMCP over streamable HTTP, stateless):

| Area | Tools |
| --- | --- |
| List | `get_list`, `add_items`, `update_items`, `remove_items`, `set_checked`, `set_section_order` |
| Checklist in chat | `show_list`, `show_checklist` |
| Suggestions and prices | `confirm_suggestion`, `dismiss_suggestion`, `save_price_quote` |
| Receipts | `import_receipt_qr`, `submit_receipt_lines`, `review_receipt`, `list_receipts`, `delete_receipt` |
| Trips and spending | `close_trip`, `set_trip_payment`, `answer_forgot`, `get_spending`, `list_trips`, `delete_trip` |
| Household | `invite_member`, `join_household`, `reset_household` |

No tool accepts a household id (it always comes from the token), writes are idempotent (`operation_id`) and conditional on a `version`, and destructive actions are explicit.

**Its own OAuth 2.1 server** ([`backend/app/oauth`](backend/app/oauth)): protected-resource and authorization-server metadata, dynamic client registration with allow-listed redirect addresses, PKCE S256, single-use codes, rotating refresh tokens stored hashed, reuse detection and RFC 7009 revocation. A second, narrower grant gives a personal finance app read-only monthly spending ([ADR-026](docs/ARCHITECTURE.md)).

**A checklist inside the chat**, two ways:

- an [MCP App](backend/app/mcp/ui/checklist.html) returned by `show_checklist` (ADR-016);
- for clients that only have a visual tool, `show_list` returns instructions, a [ready-made widget](backend/app/mcp/ui/widget.html) with the list embedded, and a Markdown fallback (ADR-023).

**Receipt import** ([`backend/app/receipts`](backend/app/receipts)): paste the 44-digit access key or QR address of a Brazilian NFC-e receipt and the server reads it from the Ceará tax office (SEFAZ-CE only), behind a fetch guard (fixed host, no redirects, size, time and rate limits). Photo lines read by the model are the fallback. The reviewed lines become the price history.

Also: a Next.js static web app with offline ticks ([`frontend/`](frontend)), FastAPI on DynamoDB with 100% test coverage, and a small AWS CDK app ([`infra/`](infra)).

## Run it locally

You need Docker with Compose. No AWS account and no secrets: DynamoDB is emulated and sign-in is a local dev token.

```bash
docker compose up --build --wait
```

| Address | What |
| --- | --- |
| http://localhost:31850 | Web app; "sign in" uses the dev user |
| http://localhost:31850/mcp | MCP server, with OAuth |
| http://localhost:31851/dev/host | The in-chat checklist in a small MCP Apps host, no chat client needed |

Connect an MCP client that runs on the same machine, for example Claude Code:

```bash
claude mcp add --transport http grocery http://localhost:31850/mcp
```

Then authenticate from `/mcp` inside Claude Code and approve the request in the browser. Hosted chat apps cannot reach `localhost`.

Stop it with `docker compose down`. The emulated database lives in memory, so data is lost. If a port is taken, copy `.env.example` to `.env` and change it.

## Development

Needs [uv](https://docs.astral.sh/uv/) and Node 22 or newer.

```bash
./scripts/check.sh   # ruff, pytest, vitest, CDK tests (all 100% coverage), next build
cd frontend && npm ci && npx playwright install chromium && npm run e2e   # needs the compose stack up
```

Decisions and their reasons: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Deploy it yourself

[`infra/`](infra) creates a Lambda built from [`backend/Dockerfile`](backend/Dockerfile), a DynamoDB table, an HTTP API, and an S3 bucket behind CloudFront. It costs money in your account. You need AWS credentials, Docker, uv, Node 22+, and an OpenID Connect provider with a public client (authorization code with PKCE, scopes `openid profile`, refresh tokens).

```bash
cd frontend && npm ci && npm run build && cd ../infra
npx -y aws-cdk@2 bootstrap                      # once per account and region
npx -y aws-cdk@2 deploy \
  -c oidc_issuer=https://id.example.com/realm \
  -c oidc_client_id=YOUR_CLIENT_ID
```

The output `AppUrl` is your site. The MCP sign-in flow needs to know that address, so deploy once more with it:

```bash
npx -y aws-cdk@2 deploy -c oidc_issuer=... -c oidc_client_id=... -c public_url=https://dxxxxxxxx.cloudfront.net
```

Register `<AppUrl>/login/` as the redirect URI and `<AppUrl>/signed-out/` as the post-logout URI at your provider. The MCP server is at `<AppUrl>/mcp`.

| Context (`-c name=value`) | |
| --- | --- |
| `oidc_issuer`, `oidc_client_id` | Your provider. Without both, the API answers 503 "sign-in is not configured". |
| `oidc_jwks_url` | If the signing keys are not at `<issuer>/.well-known/jwks.json`. |
| `oidc_logout_url` | For providers without a standard end-session endpoint, such as Amazon Cognito (`https://<domain>/logout`). |
| `public_url` | The site's address when there is no `domain`. |
| `domain`, `cert_arn` | A custom domain, with an ACM certificate for it in `us-east-1`. Replaces `public_url`. |
| `zone_id`, `zone_name` | Also create the DNS records in that Route 53 zone. |
| `finance_app_redirect_uri` | Enables the read-only spending client (ADR-026). |

The table and the bucket are kept when you destroy the stack.

## License

[MIT](LICENSE)
