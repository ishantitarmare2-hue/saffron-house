"""Production-only Vercel entry point. The Render launch path stays independent."""
from restaurant import create_app
from vercel_settings import configure_production

configure_production()
app = create_app()
