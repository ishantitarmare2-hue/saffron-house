"""Run one restaurant instance behind a cloud host's HTTPS endpoint."""
import os
from pathlib import Path
from urllib.parse import urlsplit

from waitress import serve

from app import create_app


def cloud_app():
    origin = (os.getenv("RESTAURANT_PUBLIC_URL") or os.getenv("RENDER_EXTERNAL_URL", "")).rstrip("/")
    url = urlsplit(origin)
    if url.scheme != "https" or not url.hostname or url.path or url.query or url.fragment or url.username:
        raise RuntimeError("Set RESTAURANT_PUBLIC_URL to the restaurant's HTTPS origin.")
    if len(os.environ.get("RESTAURANT_PASSWORD", "")) < 12:
        raise RuntimeError("Set RESTAURANT_PASSWORD to a private staff password of at least 12 characters.")
    os.environ["RESTAURANT_PUBLIC_URL"] = origin
    os.environ["RESTAURANT_HTTPS"] = "1"
    if os.getenv("DATABASE_URL"):
        return create_app()
    if os.getenv("RENDER"):
        raise RuntimeError("Set DATABASE_URL to the Neon connection string before deploying.")
    database = Path(os.environ["RESTAURANT_DB"])
    database.parent.mkdir(parents=True, exist_ok=True)
    return create_app(database)


if __name__ == "__main__":
    serve(cloud_app(), host="0.0.0.0", port=int(os.environ.get("PORT", "8000")),
          url_scheme="https", threads=8, max_request_body_size=32768,
          max_request_header_size=16384, channel_timeout=60)
