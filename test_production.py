import os
import secrets
import unittest
from unittest.mock import patch
from vercel_settings import configure_production


class ProductionTests(unittest.TestCase):
    def setUp(self):
        self.url = ("postgresql://saffron_vercel:" + secrets.token_hex(12) +
                    "@ep-test-pooler.region.aws.neon.tech/neondb?sslmode=require")
        env = patch.dict(os.environ, dict(VERCEL="1", VERCEL_ENV="production",
                         DATABASE_URL=self.url, SAFFRON_PRODUCTION_ENDPOINT="ep-test",
                         RESTAURANT_PUBLIC_URL="https://saffron-house-ishant.vercel.app",
                         STAFF_RECOVERY_EMAIL="owner@example.org",
                         RESEND_API_KEY="re_" + secrets.token_hex(16)), clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_https(self):
        configure_production()
        self.assertEqual(os.environ["RESTAURANT_HTTPS"], "1")

    def test_invalid_config(self):
        for option in (dict(VERCEL_ENV="preview"), dict(SAFFRON_PREVIEW_ENDPOINT="ep-test"),
                       dict(RESTAURANT_PUBLIC_URL="http://localhost"), dict(STAFF_RECOVERY_EMAIL=""),
                       dict(STAFF_RECOVERY_EMAIL="staff@example.invalid"), dict(RESEND_API_KEY=""),
                       dict(DATABASE_URL=self.url.replace("neondb", "saffron_preview")),
                       dict(DATABASE_URL=self.url.replace("saffron_vercel", "neondb_owner")),
                       dict(DATABASE_URL=self.url.replace("-pooler", ""))):
            with patch.dict(os.environ, option), self.assertRaises(RuntimeError):
                configure_production()
