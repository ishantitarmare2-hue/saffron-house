"""Shared throttles and staff authorization for all application workers."""
import hashlib
import hmac
import ipaddress
import secrets

from flask import abort, current_app, make_response, render_template, request


SCHEMA = """
CREATE TABLE IF NOT EXISTS access_events (
    event TEXT NOT NULL, bucket TEXT NOT NULL, stamp BIGINT NOT NULL,
    PRIMARY KEY(event, bucket)
);
CREATE INDEX IF NOT EXISTS access_recent ON access_events(bucket, stamp);
CREATE INDEX IF NOT EXISTS access_expiry ON access_events(stamp);
"""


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
