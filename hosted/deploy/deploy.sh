#!/usr/bin/env bash
# Run on the server, as root, from an unpacked release folder.
#   deploy.sh check | install | verify | rollback
set -euo pipefail

HOST=${STE_HOST:-}
SRC=$(cd "$(dirname "$0")/../.." && pwd)
APP=/opt/asd-ste100
ETC=/etc/asd-ste100
STATE=/var/lib/asd-ste100
FILES="mcp_server.py project-terms.yaml data/ste-dict.json scripts/validate_ste.py
hosted/server.py hosted/auth.py hosted/admin.py hosted/totp.py hosted/manage.py hosted/requirements.txt
hosted/templates/admin.html hosted/templates/admin-sign-in.html
hosted/static/tabler.min.css hosted/templates/base.html hosted/templates/sign-in.html hosted/templates/message.html"

die() { echo "FAIL: $*" >&2; exit 1; }

check() {
    [ -n "$HOST" ] || die "set STE_HOST to the DNS name of this server"
    [ "$(id -u)" = 0 ] || die "run as root"
    . /etc/os-release
    [ "$ID $VERSION_ID" = "ubuntu 24.04" ] || die "expected Ubuntu 24.04"
    for f in $FILES; do [ -f "$SRC/$f" ] || die "missing $f"; done
    (cd "$SRC" && sha256sum --quiet -c SHA256SUMS) || die "file hashes do not match"
    getent ahostsv4 "$HOST" >/dev/null || die "$HOST does not resolve"
    echo "check: ok"
}

render() { sed "s/@HOST@/$HOST/g" "$SRC/hosted/deploy/$1"; }

install_release() {
    check
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq
    apt-get install -y -qq nginx certbot python3-venv >/dev/null

    id ste100 >/dev/null 2>&1 || useradd --system --home-dir /nonexistent --shell /usr/sbin/nologin ste100
    install -d -m 755 "$APP" "$APP/releases" /var/www/certbot
    install -d -m 750 -g ste100 "$ETC"
    # The admin page edits the list, so it lives in the service's own folder.
    install -d -m 700 -o ste100 -g ste100 "$STATE"
    if ! runuser -u ste100 -- test -f "$STATE/allowed-emails.txt"; then
        old="$ETC/allowed-emails.txt"
        [ -f "$old" ] || old=/dev/null
        install -m 600 -o ste100 -g ste100 "$old" "$STATE/allowed-emails.txt"
        # Keep the old file under a name that shows it is no longer read.
        [ "$old" = /dev/null ] || mv "$old" "$old.not-used"
    fi
    printf '%s\n' "STE_PUBLIC_URL=https://$HOST" "STE_DB=/var/lib/asd-ste100/ste.sqlite" \
        "STE_ALLOWLIST=$STATE/allowed-emails.txt" >"$ETC/env.new"
    grep '^STE_REDIRECT_HOSTS=' "$ETC/env" >>"$ETC/env.new" 2>/dev/null || true
    install -m 640 -g ste100 "$ETC/env.new" "$ETC/env" && rm "$ETC/env.new"

    release="$APP/releases/$(date -u +%Y%m%d-%H%M%S)"
    for f in $FILES; do install -D -m 644 "$SRC/$f" "$release/$f"; done
    chmod 640 "$release/data/ste-dict.json"
    chgrp ste100 "$release/data/ste-dict.json"
    python3 -m venv "$release/venv"
    "$release/venv/bin/pip" install -q --disable-pip-version-check -r "$release/hosted/requirements.txt"

    previous=$(readlink "$APP/current" || true)
    [ -n "$previous" ] && echo "$previous" >"$APP/previous"
    ln -sfn "$release" "$APP/current"

    install -m 644 "$SRC/hosted/deploy/asd-ste100.service" /etc/systemd/system/
    install -m 755 "$SRC/hosted/deploy/ste-admin" /usr/local/sbin/ste-admin
    systemctl daemon-reload
    systemctl enable -q asd-ste100
    systemctl restart asd-ste100

    # Open the web ports under a timer that closes them again unless verify passes.
    # A timer from an earlier, unverified run stays armed.
    if ! ufw status | grep -q '^443/tcp'; then
        systemd-run -q --unit=ste-fw-rollback --on-active=20min \
            sh -c 'ufw delete allow 80/tcp; ufw delete allow 443/tcp'
        ufw allow 80/tcp comment 'ste web' >/dev/null
        ufw allow 443/tcp comment 'ste web' >/dev/null
    fi

    install -m 644 "$SRC/hosted/deploy/proxy.conf" /etc/nginx/snippets/asd-ste100-proxy.conf
    rm -f /etc/nginx/sites-enabled/default
    render nginx-http.conf >/etc/nginx/sites-available/asd-ste100-http
    ln -sfn /etc/nginx/sites-available/asd-ste100-http /etc/nginx/sites-enabled/
    nginx -t -q
    systemctl reload nginx

    certbot certonly -n --webroot -w /var/www/certbot -d "$HOST" --keep-until-expiring \
        --agree-tos --register-unsafely-without-email --deploy-hook "systemctl reload nginx"

    render nginx-https.conf >/etc/nginx/sites-available/asd-ste100-https
    ln -sfn /etc/nginx/sites-available/asd-ste100-https /etc/nginx/sites-enabled/
    if ! nginx -t -q; then
        rm /etc/nginx/sites-enabled/asd-ste100-https
        die "nginx rejected the configuration; https site removed"
    fi
    systemctl reload nginx
    echo "install: ok. Now run: $0 verify"
}

verify() {
    sleep 2
    systemctl is-active -q asd-ste100 || die "service is not running"
    base="https://$HOST"
    r="--resolve $HOST:443:127.0.0.1"
    for p in /.well-known/oauth-authorization-server /.well-known/oauth-protected-resource/mcp; do
        curl -fsS $r -o /dev/null "$base$p" || die "$p did not answer"
    done
    code=$(curl -s $r -o /dev/null -w '%{http_code}' -X POST -H 'Content-Type: application/json' -d '{}' "$base/mcp")
    [ "$code" = 401 ] || die "/mcp without a token gave $code, expected 401"
    code=$(curl -s $r -o /dev/null -w '%{http_code}' "$base/admin")
    [ "$code" = 200 ] || die "/admin gave $code, expected the sign-in page"
    ss -tln | grep -q '127.0.0.1:8787' || die "the service is not limited to localhost"
    systemctl stop ste-fw-rollback.timer 2>/dev/null || true
    echo "verify: ok"
}

rollback() {
    [ -s "$APP/previous" ] || die "no previous release. To take the service offline:
  systemctl disable --now asd-ste100 nginx && ufw delete allow 80/tcp && ufw delete allow 443/tcp"
    ln -sfn "$(cat "$APP/previous")" "$APP/current"
    systemctl restart asd-ste100
    echo "rollback: ok"
}

case "${1:-}" in
    check) check ;;
    install) install_release ;;
    verify) verify ;;
    rollback) rollback ;;
    *) die "use: $0 check|install|verify|rollback" ;;
esac
