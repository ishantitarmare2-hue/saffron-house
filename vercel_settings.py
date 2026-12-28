"""Fail closed if a preview is pointed at the live restaurant."""
import os
import re
import time
from urllib.parse import urlsplit


def configure_preview():
    env = os.environ
    target = urlsplit(env["DATABASE_URL"])
    endpoint = env["SAFFRON_PREVIEW_ENDPOINT"]
    if (env.get("VERCEL_ENV") != "preview" or not re.fullmatch(r"ep-[a-z0-9-]+", endpoint)
            or target.scheme not in {"postgres", "postgresql"}
            or target.username != "saffron_preview_app" or not target.password
            or target.path != "/saffron_preview" or not target.hostname
            or not target.hostname.startswith(endpoint + "-pooler.")
            or not target.hostname.endswith(".neon.tech")
            or target.query != "sslmode=require" or target.fragment):
        raise RuntimeError("Expected a pooled connection to the isolated preview database")
    host = env["VERCEL_URL"]
    if not re.fullmatch(r"[a-z0-9-]+[.]vercel[.]app", host):
        raise RuntimeError("Invalid preview hostname")
    if env.get("RESEND_API_KEY") or env.get("RENDER_EXTERNAL_URL"):
        raise RuntimeError("Production integrations are not allowed in preview")
    # The serverless runtime reserves TZ in project settings.
    if hasattr(time, "tzset"):
        env["TZ"] = "Asia/Kolkata"
        time.tzset()
    env["RESTAURANT_PUBLIC_URL"] = "https://" + host
    env["RESTAURANT_HTTPS"] = "1"
    env["STAFF_RECOVERY_EMAIL"] = "staff@example.invalid"


def configure_production():
    """Refuse preview credentials, noncanonical hosts or missing OTP delivery."""
    env = os.environ
    target = urlsplit(env["DATABASE_URL"])
    endpoint = env["SAFFRON_PRODUCTION_ENDPOINT"]
    origin = env["RESTAURANT_PUBLIC_URL"]
    address = env.get("STAFF_RECOVERY_EMAIL", "").strip()
    mail_key = env.get("RESEND_API_KEY", "")
    if (env.get("VERCEL") != "1" or env.get("VERCEL_ENV") != "production"
            or origin != "https://saffron-house-ishant.vercel.app"
            or env.get("RENDER_EXTERNAL_URL") or env.get("SAFFRON_PREVIEW_ENDPOINT")
            or not re.fullmatch(r"ep-[a-z0-9-]+", endpoint)
            or target.scheme not in {"postgres", "postgresql"}
            or target.username != "saffron_vercel" or not target.password
            or target.path != "/neondb" or not target.hostname
            or not target.hostname.startswith(endpoint + "-pooler.")
            or not target.hostname.endswith(".neon.tech")
            or target.query != "sslmode=require" or target.fragment):
        raise RuntimeError("Invalid Saffron House production configuration")
    if (not re.fullmatch(r"[^@\s]+@[^@\s]+[.][^@\s]+", address)
            or address.lower().endswith(".invalid") or not mail_key.startswith("re_")
            or mail_key != mail_key.strip() or len(mail_key) < 16):
        raise RuntimeError("Missing production email authentication settings")
    if hasattr(time, "tzset"):
        env["TZ"] = "Asia/Kolkata"
        time.tzset()
    env["RESTAURANT_HTTPS"] = "1"
