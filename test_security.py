"""Security regressions with a fresh database and synthetic credentials."""
import json
import os
import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import create_app


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "security.db"
        self.password = secrets.token_urlsafe(24)
        env = patch.dict(os.environ, RESTAURANT_PASSWORD=self.password, RESTAURANT_HTTPS="0")
        env.start()
        self.addCleanup(env.stop)
        self.app = create_app(self.db)
        self.app.testing = True
        self.client = self.app.test_client()

    def csrf(self, client):
        with client.session_transaction() as s:
            return s["csrf"]

    def login(self, client, password=None):
        client.get("/ops/login")
        return client.post("/ops/login", data={"csrf": self.csrf(client),
                                               "password": password or self.password})

    def test_form_requires_session_and_valid_token(self):
        for value in ["", "~", "invalid", "é"]:
            self.assertEqual(self.client.post("/ops/login", data={"csrf": value}).status_code, 400)
        self.assertEqual(self.client.get("/ops/payments").location, "/ops/login")

    def test_sessions_expire_and_logout_revokes(self):
        client = self.client
        self.login(client)
        self.assertEqual(client.get("/ops/floor").status_code, 200)
        previous = client.get_cookie("session").value
        client.post("/ops/logout", data={"csrf": self.csrf(client)})
        client.set_cookie("session", previous)
        self.assertEqual(client.get("/ops/floor").location, "/ops/login")
        with patch("app.time", return_value=100000):
            self.login(client)
        with patch("app.time", return_value=101801):
            self.assertEqual(client.get("/ops/orders").location, "/ops/login")

    def test_staff_change_revokes_other_sessions(self):
        other = self.app.test_client()
        self.login(other)
        self.login(self.client)
        new = secrets.token_urlsafe(24)
        result = self.client.post("/ops/password", data=dict(csrf=self.csrf(self.client),
            current_password=self.password, new_password=new, confirm_password=new))
        self.assertEqual(result.location, "/ops/floor")
        self.assertEqual(self.client.get("/ops/orders").status_code, 200)
        self.assertEqual(other.get("/ops/orders").location, "/ops/login")

    def test_short_existing_password_restricted_to_upgrade(self):
        with patch.dict(os.environ, RESTAURANT_PASSWORD="short-test"):
            client = create_app(self.db.with_name("legacy.db")).test_client()
        self.assertEqual(self.login(client, "short-test").location, "/ops/password")
        self.assertEqual(client.get("/ops/tables").location, "/ops/password")
        self.assertEqual(client.get("/ops/password").status_code, 200)
        self.assertEqual(client.post("/ops/action/close/1", data={"csrf":self.csrf(client)}).location,
                         "/ops/password")

    def test_limit_survives_new_session(self):
        with patch("app.time", return_value=100000), patch("app.check_password_hash", return_value=False):
            for _ in range(6):
                self.assertEqual(self.login(self.client).status_code, 200)
            blocked = self.login(self.app.test_client())
            self.assertEqual(blocked.status_code, 429)
            self.assertEqual(blocked.headers["Retry-After"], "60")
        with patch("app.time", return_value=100061):
            self.assertEqual(self.login(self.client).location, "/ops/floor")

    def test_cloud_headers_and_host(self):
        with patch.dict(os.environ, RESTAURANT_HTTPS="1", RESTAURANT_PUBLIC_URL="https://example.org"):
            client = create_app(self.db).test_client()
        response = client.get("/ops/login", base_url="https://example.org")
        self.assertEqual(response.status_code, 200)
        for flag in ["session=", "Secure", "HttpOnly", "SameSite=Lax", "Path=/"]:
            self.assertIn(flag, response.headers["Set-Cookie"])
        self.assertIn("Strict-Transport-Security", response.headers)
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")
        self.assertEqual(client.get("/", base_url="https://invalid.example").status_code, 400)

    def test_guest_service_does_not_disclose_wifi_password(self):
        with patch.dict(os.environ, RESTAURANT_WIFI_PASSWORD="private-test-value", RESTAURANT_WIFI_NAME="Test"):
            path = self.client.get("/m/1").location
            response = self.client.get(path + "?view=service")
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("private-test-value", response.text)
            self.login(self.client)
            self.assertIn("private-test-value", self.client.get("/ops/tables").text)

    def test_order_limit_preserves_retries(self):
        path = self.client.get("/m/1").location
        self.client.get(path)
        data = dict(csrf=self.csrf(self.client), visit="seating-0", guests=1,
                    cart=json.dumps([dict(id=1, qty=1, size="Full", spice="Mild")]))
        for _ in range(15):
            data["request_id"] = secrets.token_urlsafe(18)
            self.assertEqual(self.client.post(path+"/order", data=data).status_code, 302)
        self.assertEqual(self.client.post(path+"/order", data=data).status_code, 302)
        data["request_id"] = secrets.token_urlsafe(18)
        self.assertEqual(self.client.post(path+"/order", data=data).status_code, 429)
