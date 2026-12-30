"""Verify the address printed, copied and encoded on each menu card."""
import os
import unittest
from io import BytesIO
from unittest.mock import patch

from PIL import Image
from table_codes import qr_svg
import test_security


class TableCardTests(unittest.TestCase):
    setUp = test_security.SecurityTests.setUp
    csrf = test_security.SecurityTests.csrf
    begin_login = test_security.SecurityTests.begin_login
    login = test_security.SecurityTests.login

    @patch.dict(os.environ, RESTAURANT_PUBLIC_URL="https://menu.example.org/")
    def test_six_cards(self):
        self.login(self.client)
        page = self.client.get("/ops/tables")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.text.count("data-print-card"), 6)
        destinations = set()
        images = set()
        for number in range(1, 7):
            short = f"https://menu.example.org/m/{number}"
            self.assertEqual(page.text.count(f'href="{short}"'), 2)
            self.assertIn(f'data-copy="{short}"', page.text)
            base = f"/ops/tables/{number}"
            svg = self.client.get(base + ".svg")
            self.assertEqual(svg.mimetype, "image/svg+xml")
            self.assertEqual(svg.text, qr_svg(short))
            png = self.client.get(base + ".png")
            self.assertIn(f"Table-{number:02d}.png", png.headers["Content-Disposition"])
            self.assertTrue(png.cache_control.no_store)
            with Image.open(BytesIO(png.data)) as image:
                self.assertEqual(image.width, image.height)
                self.assertGreaterEqual(image.width, 900)
            images.add(png.data)
            guest = self.app.test_client()
            path = guest.get(f"/m/{number}").location
            self.assertEqual(path, guest.get(f"/customers?table={number}").location)
            destinations.add(path)
            menu = guest.get(path)
            self.assertIn(f"Verify table {number:02d}", menu.text)
            self.assertNotIn("data-plus", menu.text)
            self.assertIn("Unlock ordering", menu.text)
        self.assertEqual(len(destinations), 6)
        self.assertEqual(len(images), 6)
        self.assertEqual(self.client.get("/ops/tables/7.svg").status_code, 404)
        self.assertEqual(self.client.get("/ops/tables/7.png").status_code, 404)
        self.assertEqual(self.app.test_client().get("/m/7").status_code, 404)

    def test_card_access_and_origin(self):
        for ext in ("svg", "png"):
            self.assertEqual(self.client.get("/ops/tables/1." + ext).location, "/ops/login")
        self.login(self.client)
        with patch.dict(os.environ, RESTAURANT_PUBLIC_URL="javascript:invalid"):
            self.assertEqual(self.client.get("/ops/tables/1.png").status_code, 503)
            self.assertNotIn("javascript:invalid", self.client.get("/ops/tables").text)
        origin = "https://" + ("example." * 12) + "org"
        with patch.dict(os.environ, RESTAURANT_PUBLIC_URL=origin):
            self.assertEqual(self.client.get("/ops/tables/1.svg").text, qr_svg(origin + "/m/1"))
            self.assertIn("/ops/tables/1.svg", self.client.get("/ops/tables").text)
