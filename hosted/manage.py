"""Administer the hosted server.

  manage.py allow EMAIL          add an address to the list
  manage.py deny EMAIL           remove an address and its account
  manage.py reset EMAIL          delete the password and tokens of an address
  manage.py users                show listed addresses and whether they signed in
  manage.py add-client URI...    make a fixed client ID and secret (Gemini Enterprise)
  manage.py admin-setup EMAIL    make or replace an administrator for /admin
"""

from __future__ import annotations

import getpass
import os
import secrets
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import totp  # noqa: E402
from auth import MIN_ADMIN_PASSWORD, Allowlist, Store, normalize_email  # noqa: E402
from mcp.shared.auth import OAuthClientInformationFull  # noqa: E402


def drop_privileges(user: str) -> None:
    """The database folder belongs to the service, so root must not open files in it."""
    if not user or not hasattr(os, "geteuid") or os.geteuid() != 0:
        return
    import pwd

    account = pwd.getpwnam(user)
    os.setgroups([])
    os.setgid(account.pw_gid)
    os.setuid(account.pw_uid)


def admin_setup(store: Store, email: str, public_url: str) -> int:
    """Ask for a password, show a new authenticator key, and check one code from it."""
    password = getpass.getpass(f"New admin password ({MIN_ADMIN_PASSWORD} characters or more): ")
    if len(password) < MIN_ADMIN_PASSWORD or password != getpass.getpass("Type it again: "):
        print("Too short, or the two entries differ. Nothing changed.")
        return 1
    secret = totp.new_secret()
    grouped = " ".join(secret[i : i + 4] for i in range(0, len(secret), 4))
    print("\nIn your authenticator app, add an account and choose to enter a key.")
    print(f"  Account: {email}\n  Key:     {grouped}\n  Type:    time based\n")
    if totp.matching_counter(secret, input("Type the 6-digit code that the app shows: "), after=0) is None:
        print("That code is not correct. Nothing changed. Run the command again.")
        return 1
    store.set_admin(email, password, secret)
    print(f"Done. Sign in at {public_url}/admin with the next code that the app shows.")
    return 0


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    command, args = argv[0], argv[1:]
    drop_privileges(os.environ.get("STE_RUN_AS", ""))
    allowlist = Allowlist(Path(os.environ["STE_ALLOWLIST"]))
    public_url = os.environ["STE_PUBLIC_URL"]
    store = Store(Path(os.environ["STE_DB"]), allowlist, public_url, set())

    if command in ("allow", "deny", "reset") and len(args) == 1:
        email = normalize_email(args[0])
        if command == "allow" and not allowlist.add(email):
            print("That is not an email address.")
            return 2
        if command == "deny":
            allowlist.remove(email)
        if command in ("deny", "reset"):
            store.reset_user(email)
        print(f"{command}: {email}")
        return 0
    if command == "users":
        for email, registered, _ in store.people():
            print(f"{email}\t{'registered' if registered else 'not yet signed in'}")
        return 0
    if command == "admin-setup" and len(args) == 1 and "@" in args[0]:
        return admin_setup(store, normalize_email(args[0]), public_url)
    if command == "add-client" and args:
        client = OAuthClientInformationFull(
            client_id=secrets.token_hex(16),
            client_secret=secrets.token_hex(32),
            client_id_issued_at=int(time.time()),
            redirect_uris=args,
            token_endpoint_auth_method="client_secret_post",
            grant_types=["authorization_code", "refresh_token"],
            response_types=["code"],
            scope="ste offline_access",
        )
        store.save_client(client, manual=True)
        print(f"client_id:     {client.client_id}\nclient_secret: {client.client_secret}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
