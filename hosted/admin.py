"""The /admin pages: manage who may sign in.

An administrator account is made only on the server, with `ste-admin admin-setup`.
Sign-in needs a password and a one-time code. Sessions are held on the server.
"""

from __future__ import annotations

import hmac
import html
import time

from starlette.requests import Request
from starlette.responses import RedirectResponse

from auth import normalize_email

COOKIE = "__Host-ste_admin"


def register(server, store, render, headers: dict[str, str], public_url: str) -> None:
    """Add the admin routes to the MCP server."""
    # A form post needs its Origin header, which "no-referrer" would replace with "null".
    admin_headers = {**headers, "Referrer-Policy": "same-origin"}

    def page(name: str, title: str, status: int = 200, raw: dict | None = None, **values):
        response = render(name, title, status, raw=raw, **values)
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    def redirect(path: str) -> RedirectResponse:
        return RedirectResponse(path, 303, headers=admin_headers)

    def source_of(request: Request) -> str:
        # nginx sets X-Real-IP, and the service listens only on localhost.
        return request.headers.get("x-real-ip") or (request.client.host if request.client else "")

    def same_origin(request: Request) -> bool:
        return request.headers.get("origin") == public_url

    def sign_in_page(error: str = "", status: int = 200):
        return page("admin-sign-in", "Administrator sign-in", status, error=error)

    def dashboard(session, notice: str = "", error: str = "", status: int = 200):
        email, csrf = session
        token = html.escape(csrf, quote=True)
        rows = []
        for person, registered, last in store.people():
            shown = html.escape(person)
            value = html.escape(person, quote=True)
            when = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(last)) if last else "Never"
            badge = ('<span class="badge bg-green-lt">Registered</span>' if registered
                     else '<span class="badge bg-yellow-lt">Not yet signed in</span>')
            buttons = "".join(
                f'<form method="post" action="/admin/people" class="d-inline ms-1">'
                f'<input type="hidden" name="csrf" value="{token}">'
                f'<input type="hidden" name="email" value="{value}">'
                f'<button class="btn btn-sm {style}" name="action" value="{action}">{label}</button></form>'
                for action, label, style in (
                    ("reset", "Reset password", ""), ("remove", "Remove", "btn-outline-danger"))
            )
            rows.append(f"<tr><td>{shown}</td><td>{badge}</td><td>{when}</td>"
                        f'<td class="text-end">{buttons}</td></tr>')
        table = "".join(rows) or '<tr><td colspan="4" class="text-secondary">Nobody is on the list.</td></tr>'
        messages = ""
        for kind, text in (("success", notice), ("danger", error)):
            if text:
                messages += f'<div class="alert alert-{kind}" role="alert"><div>{html.escape(text)}</div></div>'
        return page("admin", "People", status, raw={"rows": table, "messages": messages},
                    admin=email, csrf=csrf)

    @server.custom_route("/admin", methods=["GET"])
    async def home(request: Request):
        session = store.admin_session(request.cookies.get(COOKIE, ""))
        return dashboard(session) if session else sign_in_page()

    @server.custom_route("/admin/login", methods=["POST"])
    async def admin_login(request: Request):
        if not same_origin(request):
            return sign_in_page("The request did not come from this site.", 403)
        form = await request.form()
        session_id = store.admin_login(
            str(form.get("email", "")), str(form.get("password", "")),
            str(form.get("code", "")), source_of(request))
        if not session_id:
            return sign_in_page("That did not work. After 5 failures, wait 15 minutes.", 401)
        response = redirect("/admin")
        response.set_cookie(COOKIE, session_id, secure=True, httponly=True, samesite="strict", path="/")
        return response

    async def checked_form(request: Request):
        """Return (session, form) for a signed-in, same-site request with the right token."""
        session = store.admin_session(request.cookies.get(COOKIE, ""))
        if not session or not same_origin(request):
            return None, None
        form = await request.form()
        if not hmac.compare_digest(str(form.get("csrf", "")).encode(), session[1].encode()):
            return None, None
        return session, form

    @server.custom_route("/admin/people", methods=["POST"])
    async def people(request: Request):
        session, form = await checked_form(request)
        if not session:
            return sign_in_page("Sign in again.", 403)
        action = str(form.get("action", ""))
        email = normalize_email(str(form.get("email", "")))
        if action == "add":
            if not store.allowlist.add(email):
                return dashboard(session, error="That is not a valid email address.", status=400)
            notice = f"Added {email}."
        elif action == "remove":
            store.allowlist.remove(email)
            store.reset_user(email)
            notice = f"Removed {email}. Their access has stopped."
        elif action == "reset":
            store.reset_user(email)
            notice = f"Reset {email}. The next sign-in sets a new password."
        else:
            return dashboard(session, error="Unknown action.", status=400)
        print(f"admin action: {action}", flush=True)
        return dashboard(session, notice=notice)

    @server.custom_route("/admin/logout", methods=["POST"])
    async def logout(request: Request):
        session, _ = await checked_form(request)
        if session:
            store.admin_logout(request.cookies.get(COOKIE, ""))
        response = redirect("/admin")
        response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict", path="/")
        return response
