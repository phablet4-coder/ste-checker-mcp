"""OAuth storage for the hosted server: an email allowlist, passwords, clients and tokens.

The MCP library supplies the OAuth endpoints (registration, PKCE, token exchange).
This module supplies the persistence and the rules about who may sign in.

A person may sign in only while their address is a line in the allowlist file.
The file is read on every check, so removing a line cuts off access at once.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import tempfile
import time
from pathlib import Path
from urllib.parse import urlparse

import totp
from mcp.server.auth.provider import (
    AccessToken,
    AuthorizationCode,
    AuthorizationParams,
    AuthorizeError,
    RefreshToken,
    RegistrationError,
    TokenError,
    construct_redirect_uri,
)
from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

ACCESS_TTL = 3600
REFRESH_TTL = 30 * 86400
CODE_TTL = 300
PENDING_TTL = 600
MIN_PASSWORD = 10
MAX_PASSWORD = 200
MAX_FAILURES = 5  # for one address from one source
MAX_FAILURES_ALL = 100  # for one address from all sources
FAILURE_WINDOW = 900
MAX_CLIENTS = 1000
UNUSED_CLIENT_TTL = 86400
ADMIN_IDLE_TTL = 1800
ADMIN_SESSION_TTL = 8 * 3600
MIN_ADMIN_PASSWORD = 12
EMAIL_RE = re.compile(r"[a-z0-9.!#$%&'*+/=?^_`{|}~-]+@[a-z0-9-]+(\.[a-z0-9-]+)+")

LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
APP_SCHEMES = {"vscode", "vscode-insiders", "cursor"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(email TEXT PRIMARY KEY, salt BLOB, hash BLOB, created INTEGER);
CREATE TABLE IF NOT EXISTS clients(client_id TEXT PRIMARY KEY, data TEXT, created INTEGER, manual INTEGER);
CREATE TABLE IF NOT EXISTS pending(rid TEXT PRIMARY KEY, client_id TEXT, params TEXT, expires INTEGER);
CREATE TABLE IF NOT EXISTS codes(digest TEXT PRIMARY KEY, client_id TEXT, data TEXT, expires INTEGER);
CREATE TABLE IF NOT EXISTS tokens(digest TEXT PRIMARY KEY, kind TEXT, family TEXT, client_id TEXT,
    email TEXT, scopes TEXT, expires INTEGER);
CREATE TABLE IF NOT EXISTS failures(email TEXT, source TEXT, at INTEGER);
CREATE TABLE IF NOT EXISTS logins(email TEXT PRIMARY KEY, at INTEGER);
CREATE TABLE IF NOT EXISTS admins(email TEXT PRIMARY KEY, salt BLOB, hash BLOB, secret TEXT, last_step INTEGER);
CREATE TABLE IF NOT EXISTS admin_sessions(digest TEXT PRIMARY KEY, email TEXT, csrf TEXT, created INTEGER, seen INTEGER);
"""


def _digest(value: str) -> str:
    """Codes and tokens are stored only as hashes."""
    return hashlib.sha256(value.encode()).hexdigest()


def _password_hash(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)


def normalize_email(email: str) -> str:
    return email.strip().lower()


class Allowlist:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def emails(self) -> list[str]:
        try:
            lines = self.path.read_text(encoding="utf-8-sig").splitlines()
        except OSError:
            return []  # no readable list means nobody gets in
        return [normalize_email(l) for l in lines if l.strip() and not l.lstrip().startswith("#")]

    def __contains__(self, email: str) -> bool:
        wanted = normalize_email(email)
        return bool(wanted) and wanted in self.emails()

    def add(self, email: str) -> bool:
        email = normalize_email(email)
        if len(email) > 254 or not EMAIL_RE.fullmatch(email):
            return False
        current = self.emails()
        if email not in current:
            self._write(current + [email])
        return True

    def remove(self, email: str) -> None:
        email = normalize_email(email)
        self._write([e for e in self.emails() if e != email])

    def _write(self, emails: list[str]) -> None:
        """Replace the file in one step, so that a reader never sees half a list."""
        handle, temporary = tempfile.mkstemp(dir=self.path.parent, prefix=".allow-")
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            stream.write("".join(f"{e}\n" for e in emails))
        os.replace(temporary, self.path)


class Store:
    """An OAuthAuthorizationServerProvider backed by SQLite."""

    def __init__(
        self,
        db_path: Path,
        allowlist: Allowlist,
        public_url: str,
        redirect_hosts: set[str],
    ) -> None:
        self.allowlist = allowlist
        self.public_url = public_url.rstrip("/")
        self.resource = f"{self.public_url}/mcp"
        self.redirect_hosts = {h.lower() for h in redirect_hosts}
        self.db = sqlite3.connect(str(db_path), check_same_thread=False, isolation_level=None)
        self.db.executescript(SCHEMA)

    # ----- clients -----

    def redirect_allowed(self, uri: str) -> bool:
        parsed = urlparse(uri)
        host = (parsed.hostname or "").lower()
        if parsed.scheme in APP_SCHEMES:
            return True
        if parsed.scheme == "http":
            return host in LOOPBACK_HOSTS
        return parsed.scheme == "https" and host in self.redirect_hosts

    async def get_client(self, client_id: str) -> OAuthClientInformationFull | None:
        row = self.db.execute("SELECT data FROM clients WHERE client_id=?", (client_id,)).fetchone()
        return OAuthClientInformationFull.model_validate_json(row[0]) if row else None

    async def register_client(self, client_info: OAuthClientInformationFull) -> None:
        for uri in client_info.redirect_uris or []:
            if not self.redirect_allowed(str(uri)):
                # The host is logged so that an administrator can add a new client app.
                print(f"registration refused: redirect {urlparse(str(uri)).scheme}://{urlparse(str(uri)).hostname}",
                      flush=True)
                raise RegistrationError("invalid_redirect_uri", "This redirect address is not permitted.")
        self.save_client(client_info, manual=False)

    def save_client(self, client_info: OAuthClientInformationFull, manual: bool) -> None:
        now = int(time.time())
        self.db.execute(
            "DELETE FROM clients WHERE manual=0 AND created<? AND client_id NOT IN "
            "(SELECT client_id FROM tokens WHERE expires>?)",
            (now - UNUSED_CLIENT_TTL, now),
        )
        if not manual and self.db.execute("SELECT COUNT(*) FROM clients").fetchone()[0] >= MAX_CLIENTS:
            # Make room. An app that is in a sign-in now, or holds tokens, is kept.
            self.db.execute(
                "DELETE FROM clients WHERE client_id=(SELECT client_id FROM clients WHERE manual=0 "
                "AND created<? AND client_id NOT IN (SELECT client_id FROM tokens WHERE expires>?) "
                "ORDER BY created LIMIT 1)",
                (now - PENDING_TTL, now),
            )
        if not manual and self.db.execute("SELECT COUNT(*) FROM clients").fetchone()[0] >= MAX_CLIENTS:
            raise RegistrationError("invalid_client_metadata", "Too many registered clients. Try later.")
        self.db.execute(
            "INSERT INTO clients VALUES(?,?,?,?)",
            (client_info.client_id, client_info.model_dump_json(), now, int(manual)),
        )

    # ----- sign-in -----

    async def authorize(self, client: OAuthClientInformationFull, params: AuthorizationParams) -> str:
        if params.resource and params.resource.rstrip("/") not in (self.resource, self.public_url):
            raise AuthorizeError("invalid_target", "Unknown resource.")
        now = int(time.time())
        self.db.execute("DELETE FROM pending WHERE expires<?", (now,))
        rid = secrets.token_urlsafe(32)
        self.db.execute(
            "INSERT INTO pending VALUES(?,?,?,?)",
            (rid, client.client_id, params.model_dump_json(), now + PENDING_TTL),
        )
        return f"{self.public_url}/login?rid={rid}"

    def pending(self, rid: str) -> tuple[str, AuthorizationParams] | None:
        row = self.db.execute(
            "SELECT client_id, params FROM pending WHERE rid=? AND expires>?", (rid, int(time.time()))
        ).fetchone()
        return (row[0], AuthorizationParams.model_validate_json(row[1])) if row else None

    def check_password(self, email: str, password: str, confirm: str, source: str = "") -> bool:
        """Sign in, or set the password on the first use of a listed address."""
        email = normalize_email(email)
        now = int(time.time())
        self.db.execute("DELETE FROM failures WHERE at<?", (now - FAILURE_WINDOW,))
        here, everywhere = self.db.execute(
            "SELECT COALESCE(SUM(source=?), 0), COUNT(*) FROM failures WHERE email=?", (source, email)
        ).fetchone()
        if here >= MAX_FAILURES or everywhere >= MAX_FAILURES_ALL or len(password) > MAX_PASSWORD:
            return False
        row = self.db.execute("SELECT salt, hash FROM users WHERE email=?", (email,)).fetchone()
        listed = email in self.allowlist
        # Hash in every case, so that response time does not show who has an account.
        computed = _password_hash(password, row[0] if row else b"\0" * 16)
        ok = False
        if listed and row:
            ok = hmac.compare_digest(computed, row[1])
        elif listed and len(password) >= MIN_PASSWORD and password == confirm:
            salt = secrets.token_bytes(16)
            self.db.execute(
                "INSERT INTO users VALUES(?,?,?,?)", (email, salt, _password_hash(password, salt), now)
            )
            ok = True
        if ok:
            self.db.execute("INSERT OR REPLACE INTO logins VALUES(?,?)", (email, now))
        else:
            self.db.execute("INSERT INTO failures VALUES(?,?,?)", (email, source, now))
        return ok

    def complete_login(self, rid: str, email: str) -> str | None:
        """Turn a pending request into a single-use code and return the redirect."""
        found = self.pending(rid)
        if not found:
            return None
        client_id, params = found
        if self.db.execute("DELETE FROM pending WHERE rid=?", (rid,)).rowcount != 1:
            return None
        code = secrets.token_urlsafe(32)
        expires = int(time.time()) + CODE_TTL
        record = AuthorizationCode(
            code=code,
            scopes=params.scopes or [],
            expires_at=expires,
            client_id=client_id,
            code_challenge=params.code_challenge,
            redirect_uri=params.redirect_uri,
            redirect_uri_provided_explicitly=params.redirect_uri_provided_explicitly,
            resource=self.resource,
            subject=normalize_email(email),
        )
        self.db.execute("DELETE FROM codes WHERE expires<?", (int(time.time()),))
        self.db.execute(
            "INSERT INTO codes VALUES(?,?,?,?)",
            (_digest(code), client_id, record.model_dump_json(exclude={"code"}), expires),
        )
        return construct_redirect_uri(
            str(params.redirect_uri), code=code, state=params.state, iss=self.public_url
        )

    # ----- codes and tokens -----

    async def load_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: str
    ) -> AuthorizationCode | None:
        row = self.db.execute(
            "SELECT data FROM codes WHERE digest=? AND client_id=?",
            (_digest(authorization_code), client.client_id),
        ).fetchone()
        return AuthorizationCode(code=authorization_code, **json.loads(row[0])) if row else None

    async def exchange_authorization_code(
        self, client: OAuthClientInformationFull, authorization_code: AuthorizationCode
    ) -> OAuthToken:
        used = self.db.execute("DELETE FROM codes WHERE digest=?", (_digest(authorization_code.code),))
        email = authorization_code.subject or ""
        if used.rowcount != 1 or email not in self.allowlist:
            raise TokenError("invalid_grant", "The authorization code is not valid.")
        return self._issue(client.client_id, email, authorization_code.scopes, secrets.token_hex(16))

    def _issue(self, client_id: str, email: str, scopes: list[str], family: str) -> OAuthToken:
        now = int(time.time())
        self.db.execute("DELETE FROM tokens WHERE expires<?", (now,))
        access, refresh = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        for value, kind, ttl in ((access, "access", ACCESS_TTL), (refresh, "refresh", REFRESH_TTL)):
            self.db.execute(
                "INSERT INTO tokens VALUES(?,?,?,?,?,?,?)",
                (_digest(value), kind, family, client_id, email, " ".join(scopes), now + ttl),
            )
        return OAuthToken(
            access_token=access,
            token_type="Bearer",
            expires_in=ACCESS_TTL,
            refresh_token=refresh,
            scope=" ".join(scopes) or None,
        )

    def _load_token(self, token: str, kind: str):
        row = self.db.execute(
            "SELECT client_id, email, scopes, expires FROM tokens WHERE digest=? AND kind=? AND expires>?",
            (_digest(token), kind, int(time.time())),
        ).fetchone()
        if not row or row[1] not in self.allowlist:
            return None
        return row

    async def load_access_token(self, token: str) -> AccessToken | None:
        row = self._load_token(token, "access")
        if not row:
            return None
        client_id, email, scopes, expires = row
        return AccessToken(
            token=token,
            client_id=client_id,
            scopes=scopes.split(),
            expires_at=expires,
            resource=self.resource,
            subject=email,
        )

    async def load_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: str
    ) -> RefreshToken | None:
        row = self._load_token(refresh_token, "refresh")
        if not row or row[0] != client.client_id:
            return None
        client_id, email, scopes, expires = row
        return RefreshToken(
            token=refresh_token,
            client_id=client_id,
            scopes=scopes.split(),
            expires_at=expires,
            subject=email,
        )

    async def exchange_refresh_token(
        self, client: OAuthClientInformationFull, refresh_token: RefreshToken, scopes: list[str]
    ) -> OAuthToken:
        row = self.db.execute(
            "SELECT family FROM tokens WHERE digest=?", (_digest(refresh_token.token),)
        ).fetchone()
        if not row:
            raise TokenError("invalid_grant", "The refresh token is not valid.")
        self.db.execute("DELETE FROM tokens WHERE family=?", (row[0],))
        return self._issue(client.client_id, refresh_token.subject or "", scopes, row[0])

    async def revoke_token(self, token: AccessToken | RefreshToken) -> None:
        self.db.execute(
            "DELETE FROM tokens WHERE family IN (SELECT family FROM tokens WHERE digest=?)",
            (_digest(token.token),),
        )

    async def exchange_identity_assertion(self, client, params) -> OAuthToken:
        raise TokenError("unsupported_grant_type", "Not supported.")

    # ----- administration -----

    def reset_user(self, email: str) -> None:
        email = normalize_email(email)
        self.db.execute("DELETE FROM codes WHERE json_extract(data, '$.subject')=?", (email,))
        self.db.execute("DELETE FROM users WHERE email=?", (email,))
        self.db.execute("DELETE FROM tokens WHERE email=?", (email,))
        self.db.execute("DELETE FROM failures WHERE email=?", (email,))
        self.db.execute("DELETE FROM logins WHERE email=?", (email,))

    def people(self) -> list[tuple[str, bool, int | None]]:
        """Each listed address, whether it has a password, and its last sign-in time."""
        registered = {r[0] for r in self.db.execute("SELECT email FROM users")}
        last = dict(self.db.execute("SELECT email, at FROM logins"))
        return [(e, e in registered, last.get(e)) for e in sorted(set(self.allowlist.emails()))]

    # ----- administrators -----

    def set_admin(self, email: str, password: str, secret: str) -> None:
        """Make or replace an administrator. Only the server's command line calls this."""
        email, salt = normalize_email(email), secrets.token_bytes(16)
        self.db.execute(
            "INSERT OR REPLACE INTO admins VALUES(?,?,?,?,0)",
            (email, salt, _password_hash(password, salt), secret),
        )
        self.db.execute("DELETE FROM admin_sessions WHERE email=?", (email,))
        self.db.execute("DELETE FROM failures WHERE email=?", (f"admin:{email}",))

    def admin_login(self, email: str, password: str, code: str, source: str) -> str | None:
        """Return a new session identifier when both factors are right."""
        email = normalize_email(email)
        key, now = f"admin:{email}", int(time.time())
        self.db.execute("DELETE FROM failures WHERE at<?", (now - FAILURE_WINDOW,))
        here, everywhere = self.db.execute(
            "SELECT COALESCE(SUM(source=?), 0), COUNT(*) FROM failures WHERE email=?", (source, key)
        ).fetchone()
        if here >= MAX_FAILURES or everywhere >= MAX_FAILURES_ALL or len(password) > MAX_PASSWORD:
            return None
        row = self.db.execute(
            "SELECT salt, hash, secret, last_step FROM admins WHERE email=?", (email,)
        ).fetchone()
        computed = _password_hash(password, row[0] if row else b"\0" * 16)
        step = None
        if row and hmac.compare_digest(computed, row[1]):
            step = totp.matching_counter(row[2], code, after=row[3])
        if step is None:
            self.db.execute("INSERT INTO failures VALUES(?,?,?)", (key, source, now))
            return None
        self.db.execute("UPDATE admins SET last_step=? WHERE email=?", (step, email))  # one use only
        session_id = secrets.token_urlsafe(32)
        self.db.execute(
            "INSERT INTO admin_sessions VALUES(?,?,?,?,?)",
            (_digest(session_id), email, secrets.token_urlsafe(32), now, now),
        )
        return session_id

    def admin_session(self, session_id: str) -> tuple[str, str] | None:
        """Return (email, csrf token) for a live session, and mark it as used."""
        now = int(time.time())
        self.db.execute(
            "DELETE FROM admin_sessions WHERE seen<? OR created<?",
            (now - ADMIN_IDLE_TTL, now - ADMIN_SESSION_TTL),
        )
        row = self.db.execute(
            "SELECT s.email, s.csrf FROM admin_sessions s JOIN admins a ON a.email=s.email WHERE s.digest=?",
            (_digest(session_id),),
        ).fetchone()
        if not row:
            return None
        self.db.execute("UPDATE admin_sessions SET seen=? WHERE digest=?", (now, _digest(session_id)))
        return row[0], row[1]

    def admin_logout(self, session_id: str) -> None:
        self.db.execute("DELETE FROM admin_sessions WHERE digest=?", (_digest(session_id),))
