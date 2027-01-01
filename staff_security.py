"""Shared throttles and staff authorization for all application workers."""
import hashlib
import hmac
import ipaddress
import secrets
import re

from flask import abort, current_app, make_response, render_template, request


SCHEMA = """
CREATE TABLE IF NOT EXISTS staff_accounts (
    uid TEXT PRIMARY KEY, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('manager','waiter','chef')),
    enabled INTEGER NOT NULL CHECK(enabled IN (0,1)), revision TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS access_events (
    event TEXT NOT NULL, bucket TEXT NOT NULL, stamp BIGINT NOT NULL,
    PRIMARY KEY(event, bucket)
);
CREATE INDEX IF NOT EXISTS access_recent ON access_events(bucket, stamp);
CREATE INDEX IF NOT EXISTS access_expiry ON access_events(stamp);
"""


ROLES = ("manager", "waiter", "chef")
SERVICE = {"floor", "orders", "payments", "adjustments"}
PAGES = {
    "owner": SERVICE | {"analytics", "menu", "kitchen", "rewards", "customers", "tables", "accounts", "password"},
    "manager": SERVICE | {"menu", "kitchen", "rewards", "tables", "password"},
    "waiter": SERVICE | {"password"},
    "chef": {"kitchen", "password"},
}
ENDPOINTS = {
    "adjustment_desk":"adjustments", "request_adjustment":"adjustments", "decide_adjustment":"accounts",
    "analytics":"analytics", "analytics_export":"analytics",
    "manage_menu":"menu", "save_menu":"menu", "payment_desk":"payments", "receipt":"payments",
    "customer_desk":"customers", "customer_export":"customers", "reward_desk":"rewards",
    "table_qr":"tables", "guest_wifi_qr":"tables", "change_password":"password", "accounts":"accounts",
}
ACTIONS = {
    "send":"orders", "serve":"orders", "decline":"orders", "ticket":"kitchen",
    "table-code":"floor", "revoke-devices":"floor", "close":"floor", "assign":"floor",
    "arrive":"floor", "confirm":"payments", "reward-approve":"rewards", "reward-reject":"rewards",
}


def allowed(role, endpoint, path, args):
    if role not in PAGES:
        return False
    if endpoint in {"logout", "workspace"}:
        return True
    if endpoint in {"sign_out_others", "save_guest_wifi"}:
        return role == "owner"
    page = ENDPOINTS.get(endpoint)
    if endpoint == "floor":
        page = path.rsplit("/", 1)[-1]
    if endpoint == "staff_action":
        page = ACTIONS.get(args.get("action"))
    return page in PAGES[role]


def valid_email(email):
    return (len(email) <= 254 and email.isascii() and
            bool(re.fullmatch(r"[a-z0-9._%+\-]{1,64}@[a-z0-9.\-]+\.[a-z]{2,63}", email)))


def client_address(vercel):
    # Only the Vercel runtime supplies trusted proxy metadata. Ignore forwarded
    # headers on direct connections, including local testing.
    address = request.remote_addr or ""
    if vercel:
        address = request.headers.get("X-Vercel-Forwarded-For", address)
    try:
        ip = ipaddress.ip_address(address.strip())
        if ip.version == 6:
            return str(ip.ipv4_mapped or ipaddress.ip_network((ip, 64), strict=False))
        return str(ip)
    except ValueError:
        return "unknown"


def reserve(conn, now, back, limits):
    """Sliding windows inside the same serialized write as the protected action."""
    buckets = {hmac.new(current_app.secret_key.encode(), label.encode(), hashlib.sha256).hexdigest(): rules
               for label, rules in limits.items()}
    conn.execute("DELETE FROM access_events WHERE stamp<=?", (now - 900,))
    marks = ",".join("?" for _ in buckets)
    events = {key: [] for key in buckets}
    rows = conn.execute(f"SELECT bucket, stamp FROM access_events WHERE bucket IN ({marks}) ORDER BY stamp DESC",
                        tuple(buckets)).fetchall()
    for row in rows:
        events[row["bucket"]].append(row["stamp"])
    wait = max([0] + [events[key][limit-1] + seconds - now for key, rules in buckets.items()
                      for limit, seconds in rules if len(events[key]) >= limit])
    if wait:
        response = make_response(render_template("access_message.html", wait=wait, back=back), 429)
        response.headers["Retry-After"] = str(wait)
        abort(response)
    event = secrets.token_hex(16)
    conn.executemany("INSERT INTO access_events(event,bucket,stamp) VALUES(?,?,?)",
                     [(event, key, now) for key in buckets])
    return event
