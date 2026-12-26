"""OAuth server constants: scope, allowed client redirects, lifetimes, storage key prefixes."""

import re

SCOPE = "grocery:mcp"
SPENDING_SCOPE = "grocery:spending.read"  # connected apps: the monthly spending total, nothing else (ADR-026)
# The finance app is a known client, not a registered one: only it can ask for SPENDING_SCOPE. Its single redirect URI comes
# from FINANCE_APP_REDIRECT_URI (exact match) and must be a plain https URL, no query, fragment or userinfo.
FINANCE_APP_ID, FINANCE_APP_NAME = "finance-app", "App de finanças"
FINANCE_APP_REDIRECT = re.compile(r"https://[a-z0-9.-]+(?::\d{1,5})?(?:/[A-Za-z0-9._~-]+)+/?")
ALREADY_CONNECTED = "household_already_connected"
ALLOWED_REDIRECTS = frozenset(
    {
        "https://claude.ai/api/mcp/auth_callback",
        "https://claude.com/api/mcp/auth_callback",
        "https://chatgpt.com/connector_platform_oauth_redirect",
    }
)
# Each ChatGPT app gets its own callback: match the exact host and path shape, nothing looser (phase 0 verifies it).
CHATGPT_CALLBACK = re.compile(r"https://chatgpt\.com/connector/oauth/[A-Za-z0-9_-]{1,64}")


# Gemini's custom connector registers six Google-hosted URIs (prod/sandbox/test x /r/ /a/) bound to one connector id.
# fullmatch on a fixed host and path shape: no open redirect, and consent still needs the user.
GOOGLE_REDIRECT = re.compile(
    r"https://oauth-redirect(-sandbox|-test)?\.googleusercontent\.com/[ra]/user_bound_custom-mcp-[0-9a-f]{24}"
)
# Native/CLI clients (Gemini CLI, local tools) redirect to a loopback port they pick at run time (RFC 8252): the port
# may vary, the host and path may not. Only the user's own machine can receive it, and PKCE protects the code.
LOOPBACK_CALLBACK = re.compile(r"http://(?:localhost|127\.0\.0\.1|\[::1\]):\d{2,5}/(?:oauth/)?callback")


PENDING_TTL, CODE_TTL, ACCESS_TTL = 600, 60, 3600
REFRESH_TTL, CLIENT_TTL, CODE_KEEP = 30 * 86400, 90 * 86400, 86400
MAX_REGISTRATIONS_PER_HOUR = 30  # registration is public: bound what an anonymous caller can write
MAX_REDIRECT_URIS, MAX_CLIENT_NAME = 6, 100  # Gemini registers six redirect URIs at once

CLIENT, RATE, PENDING, CODE, TOKEN, GRANT = "MCPCLIENT#", "MCPRATE#", "MCPPEND#", "MCPCODE#", "MCPTOKEN#", "GRANT#"
LINK = "MCPLINK#"  # + household id: the household's one spending grant
VERIFIER = re.compile(r"[A-Za-z0-9._~-]{43,128}")
CHALLENGE = re.compile(r"[A-Za-z0-9_-]{43}")
