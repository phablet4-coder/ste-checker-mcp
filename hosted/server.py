"""Hosted ASD-STE100 MCP server: streamable HTTP with OAuth sign-in.

It offers one tool, validate_ste_text. There is no file tool, because a remote
caller's files are not on this machine. Submitted text is not stored or logged.

Environment:
  STE_PUBLIC_URL      https://host.example (no path)
  STE_DB              SQLite file for accounts and tokens
  STE_ALLOWLIST       text file, one permitted email address on each line
  STE_REDIRECT_HOSTS  comma-separated https hosts that may receive sign-ins
"""

from __future__ import annotations

import html
import os
import sys
from pathlib import Path
from string import Template
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

import admin  # noqa: E402
import mcp_server  # noqa: E402  (the local stdio server holds the shared checks)
from auth import MIN_PASSWORD, Allowlist, Store  # noqa: E402
from mcp.server.auth.settings import (  # noqa: E402
    AuthSettings,
    ClientRegistrationOptions,
    RevocationOptions,
)
from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp.server.transport_security import TransportSecuritySettings  # noqa: E402
from starlette.requests import Request  # noqa: E402
from starlette.responses import FileResponse, HTMLResponse, RedirectResponse  # noqa: E402

# Hosts shared by many customers of a platform (for example Copilot Studio) are left out on
# purpose. Add one to STE_REDIRECT_HOSTS only when somebody needs it.
DEFAULT_REDIRECT_HOSTS = ",".join(
    [
        "claude.ai",
        "claude.com",
        "chatgpt.com",
        "gemini.google.com",
        "vscode.dev",
        "insiders.vscode.dev",
    ]
)
MAX_BODY_BYTES = 1_048_576
# Some patterns in the checker take quadratic time on a long line. These limits keep the
# slowest accepted input to a few seconds, so that one caller cannot stall the service.
MAX_TEXT_CHARS = 65_536
MAX_LINE_CHARS = 4_000
PAGE_HEADERS = {
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; img-src data:; base-uri 'none'; frame-ancestors 'none'",
}

HERE = Path(__file__).resolve().parent
TEMPLATES = {
    name: Template((HERE / "templates" / f"{name}.html").read_text(encoding="utf-8"))
    for name in ("base", "sign-in", "message", "admin-sign-in", "admin")
}
STYLESHEET = HERE / "static" / "tabler.min.css"


def render(name: str, title: str, status: int = 200, raw: dict | None = None, **values) -> HTMLResponse:
    """Fill a template. Every value is escaped here, except `raw`, which the caller escapes."""
    safe = {key: html.escape(str(value), quote=True) for key, value in values.items()}
    error = safe.pop("error", "")
    safe["error"] = f'<div class="alert alert-danger" role="alert"><div>{error}</div></div>' if error else ""
    content = TEMPLATES[name].substitute({**safe, **(raw or {})})
    width = "container-narrow" if name == "admin" else "container-tight"
    body = TEMPLATES["base"].substitute(title=html.escape(title), content=content, width=width)
    return HTMLResponse(body, status_code=status, headers=PAGE_HEADERS)


def destination_label(redirect_uri: str) -> str:
    parsed = urlparse(redirect_uri)
    if parsed.scheme == "http":
        return "an application on this computer"
    if parsed.scheme == "https":
        return parsed.hostname or "an unknown address"
    return f"the {parsed.scheme} application"


def build(public_url: str, db_path: Path, allowlist_path: Path, redirect_hosts: set[str]):
    """Return the ASGI application and its store."""
    public_url = public_url.rstrip("/")
    store = Store(db_path, Allowlist(allowlist_path), public_url, redirect_hosts)
    server = MCPServer(
        "asd-ste100-issue9",
        auth_server_provider=store,
        auth=AuthSettings(
            issuer_url=public_url,
            resource_server_url=f"{public_url}/mcp",
            client_registration_options=ClientRegistrationOptions(
                enabled=True, default_scopes=["ste", "offline_access"]
            ),
            revocation_options=RevocationOptions(enabled=True),
            validate_token_resource=True,
        ),
        log_level="WARNING",
    )

    @server.tool()
    def validate_ste_text(text: str, mode: str = "procedure") -> dict:
        """Check text against ASD-STE100 Issue 9. Mode is 'procedure' or 'descriptive'."""
        if len(text) > MAX_TEXT_CHARS or any(len(line) > MAX_LINE_CHARS for line in text.splitlines()):
            return {
                "ok": False,
                "error": "payload_too_large",
                "message": f"Send at most {MAX_TEXT_CHARS} characters, "
                f"with lines of at most {MAX_LINE_CHARS} characters.",
            }
        report = mcp_server.validate_ste_text(text, mode)
        report.pop("vocab", None)  # a path on this server
        return report

    def page(params, rid: str, error: str = "", status: int = 200) -> HTMLResponse:
        return render(
            "sign-in", "Sign in: STE checker", status,
            destination=destination_label(str(params.redirect_uri)),
            rid=rid, error=error, minimum=MIN_PASSWORD,
        )

    def expired() -> HTMLResponse:
        return render(
            "message", "Link not valid: STE checker", 400,
            heading="This sign-in link is not valid",
            detail="The link is old or was used before. Start the sign-in again from your app.",
        )

    @server.custom_route("/static/tabler.min.css", methods=["GET"])
    async def stylesheet(request: Request):
        return FileResponse(STYLESHEET, media_type="text/css", headers={"Cache-Control": "max-age=86400"})

    @server.custom_route("/login", methods=["GET", "POST"])
    async def login(request: Request):
        if request.method == "GET":
            rid = request.query_params.get("rid", "")
            found = store.pending(rid)
            return page(found[1], rid) if found else expired()
        form = await request.form()
        rid = str(form.get("rid", ""))
        found = store.pending(rid)
        if not found:
            return expired()
        email = str(form.get("email", ""))
        # nginx sets X-Real-IP, and the service listens only on localhost.
        source = request.headers.get("x-real-ip") or (request.client.host if request.client else "")
        password, confirm = str(form.get("password", "")), str(form.get("confirm", ""))
        if not store.check_password(email, password, confirm, source):
            return page(
                found[1],
                rid,
                "That did not work. Check your email and password. "
                "On your first sign-in, type the same password in both boxes. "
                "After 5 failures, wait 15 minutes.",
                401,
            )
        target = store.complete_login(rid, email)
        return RedirectResponse(target, 303, headers=PAGE_HEADERS) if target else expired()

    admin.register(server, store, render, PAGE_HEADERS, public_url)

    host = urlparse(public_url).netloc
    app = server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        max_request_body_size=MAX_BODY_BYTES,
        transport_security=TransportSecuritySettings(
            allowed_hosts=[host],
            allowed_origins=[public_url, "https://claude.ai", "https://chatgpt.com", "https://gemini.google.com"],
        ),
    )
    return app, store


def from_environment():
    hosts = os.environ.get("STE_REDIRECT_HOSTS", "").strip() or DEFAULT_REDIRECT_HOSTS
    return build(
        os.environ["STE_PUBLIC_URL"],
        Path(os.environ["STE_DB"]),
        Path(os.environ["STE_ALLOWLIST"]),
        {h.strip() for h in hosts.split(",") if h.strip()},
    )


def main() -> None:
    import uvicorn

    app, _ = from_environment()
    # nginx terminates TLS and keeps the access log, without query strings.
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("STE_PORT", "8787")),
                access_log=False, log_level="warning")


if __name__ == "__main__":
    main()
