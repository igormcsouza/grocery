"""Local development only: a tiny MCP Apps *host* so the in-chat checklist can be tried and tested without Claude.

`/dev/host` embeds the app in an iframe and speaks the host side of the MCP Apps postMessage protocol; its `tools/call`
requests run the real MCP tools in-process (as the fixed dev user). Never mounted outside ENV=local."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastmcp import Client

from app.mcp.render import widget_html
from app.mcp.server import build_mcp, checklist_html

router = APIRouter(prefix="/dev")
_mcp = build_mcp()

HOST = """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>MCP Apps dev host</title>
<style>body{font:15px system-ui;margin:0;padding:1rem;background:#f4f4f5}.chat{max-width:34rem;margin:0 auto}iframe{width:100%;border:0;display:block}</style>
<div class="chat"><p>Claude: aqui está a sua lista.</p><iframe id="f" title="Lista de compras" sandbox="allow-scripts allow-same-origin"></iframe></div>
<script>
const f = document.getElementById("f");
const VARS = matchMedia("(prefers-color-scheme: dark)").matches
  ? { "--color-background-primary": "#212121", "--color-background-secondary": "#2b2b2b", "--color-text-primary": "#ececec", "--color-text-secondary": "#a3a3a3", "--color-border-primary": "#3f3f3f" }
  : { "--color-background-primary": "#ffffff", "--color-background-secondary": "#f3f3f1", "--color-text-primary": "#1a1a1a", "--color-text-secondary": "#666666", "--color-border-primary": "#dcdcd6" }; // what Claude sends (names from the MCP Apps spec)
const dark = matchMedia("(prefers-color-scheme: dark)").matches;
document.body.style.cssText += `;background:${dark ? "#212121" : "#ffffff"};color:${dark ? "#ececec" : "#111"}`; // a stand-in for the chat background
const reply = (id, result) => f.contentWindow.postMessage({ jsonrpc: "2.0", id, result }, "*");
const call = async (name, args) => (await fetch("/dev/tools/" + name, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(args || {}) })).json();
addEventListener("message", async (e) => {
  if (e.source !== f.contentWindow) return;
  const m = e.data;
  if (m.method === "ui/initialize") reply(m.id, { protocolVersion: "2025-11-21", hostInfo: { name: "dev-host", version: "0" }, hostCapabilities: {}, hostContext: { theme: dark ? "dark" : "light", ...(new URLSearchParams(location.search).has("novars") ? {} : { styles: { variables: VARS } }) } });
  else if (m.method === "tools/call") reply(m.id, await call(m.params.name, m.params.arguments));
  else if (m.method === "ui/message") { window.lastUiMessage = m.params; reply(m.id, {}); }
  else if (m.method === "ui/notifications/size-changed") f.style.height = m.params.height + "px";
  else if (m.method === "ui/notifications/initialized") f.contentWindow.postMessage({ jsonrpc: "2.0", method: "ui/notifications/tool-result", params: await call("show_checklist") }, "*");
});
fetch("/dev/app").then((r) => r.text()).then((h) => (f.srcdoc = h));
</script>"""


@router.get("/host", response_class=HTMLResponse)
def host() -> str:
    return HOST


@router.get("/app", response_class=HTMLResponse)
def app_html() -> str:
    return checklist_html()


@router.post("/tools/{name}")
async def run_tool(name: str, request: Request):
    async with Client(_mcp) as c:
        res = await c.call_tool(name, await request.json(), raise_on_error=False)
    return {
        "content": [{"type": "text", "text": b.text} for b in res.content if hasattr(b, "text")],
        "structuredContent": res.structured_content,
        "isError": res.is_error,
    }


WIDGET_PAGE = """<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>Widget dev</title>
<style>:root{%VARS%}body{margin:0;padding:1rem;background:var(--page);color:var(--text-primary);font:16px/1.5 system-ui}main{max-width:34rem;margin:0 auto}
button,input,select{font:inherit;color:inherit;background:transparent;border:0.5px solid var(--border-strong);border-radius:var(--radius);padding:.5rem .75rem;min-height:40px}</style>
<main><p>Claude: aqui está a sua lista.</p>
%STUB%
%WIDGET%</main>"""

LIGHT = "--page:#fff;--surface-2:#fff;--border:#e3e3de;--border-strong:#b8b8b0;--text-primary:#1a1a1a;--text-secondary:#666;--text-success:#2f7d32;--text-danger:#b3261e;--radius:8px"
DARK = "--page:#212121;--surface-2:#2b2b2b;--border:#3d3d3d;--border-strong:#666;--text-primary:#ececec;--text-secondary:#a3a3a3;--text-success:#5fbf67;--text-danger:#f2877f;--radius:8px"


@router.get("/widget", response_class=HTMLResponse)
async def widget(dark: bool = False, nosend: bool = False) -> str:
    """The model-drawn checklist as Claude's visual sandbox would show it: its CSS variables and a `sendPrompt` stub."""
    async with Client(_mcp) as c:
        data = (await c.call_tool("get_list", {})).structured_content
    stub = (
        "" if nosend else "<script>window.sendPrompt = (text) => { window.lastPrompt = text; };</script>"
    )  # some clients have no sendPrompt
    return WIDGET_PAGE.replace("%VARS%", DARK if dark else LIGHT).replace("%STUB%", stub).replace("%WIDGET%", widget_html(data))
