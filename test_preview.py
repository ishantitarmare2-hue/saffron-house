import os
import secrets
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from table_codes import qr_svg
from vercel_settings import configure_preview


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.url = ("postgresql://saffron_preview_app:" + secrets.token_hex(8) +
                    "@ep-test-pooler.region.aws.neon.tech/saffron_preview?sslmode=require")
        env = patch.dict(os.environ, dict(VERCEL_ENV="preview", VERCEL_URL="test.vercel.app",
                         DATABASE_URL=self.url, SAFFRON_PREVIEW_ENDPOINT="ep-test"), clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_origin(self):
        configure_preview()
        self.assertEqual(os.environ["RESTAURANT_PUBLIC_URL"], "https://test.vercel.app")

    def test_fail_closed(self):
        for setting in (dict(VERCEL_ENV="production"), dict(RESEND_API_KEY="invalid"),
                        dict(VERCEL_URL="test.vercel.app.invalid"), dict(SAFFRON_PREVIEW_ENDPOINT="ep-other")):
            with patch.dict(os.environ, setting), self.assertRaises(RuntimeError):
                configure_preview()
        for field, replacement in (("saffron_preview_app", "owner"), ("-pooler", ""),
                                   ("/saffron_preview?", "/neondb?"), ("require", "disable")):
            with patch.dict(os.environ, DATABASE_URL=self.url.replace(field, replacement)), self.assertRaises(RuntimeError):
                configure_preview()

    def test_long_invite(self):
        link = "https://" + "a"*61 + ".vercel.app/demo/" + "b"*22 + "/join/" + "c"*22
        self.assertTrue(ElementTree.fromstring(qr_svg(link)).tag.endswith("svg"))
