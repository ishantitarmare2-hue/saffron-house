"""Entrypoint for the Vercel Preview bundle only."""
from restaurant import create_app
from vercel_settings import configure_preview

configure_preview()
app = create_app()
