import sqlite3
from contextlib import closing
from unittest import TestCase
from unittest.mock import patch

import test_security


class AccessTests(TestCase):
    setUp = test_security.SecurityTests.setUp
    csrf = test_security.SecurityTests.csrf
    login = test_security.SecurityTests.login
    begin_login = test_security.SecurityTests.begin_login

    def test_code_limits_survive_replacement_and_cookie_rotation(self):
        staff = self.client
        self.login(staff)
        path = staff.application.test_client().get("/m/1").location
        def claim(code):
            phone = self.app.test_client()
            phone.get(path)
            return phone.post(path+"/check-in", data=dict(csrf=self.csrf(phone), code=code))
        with patch("app.time", return_value=2000000000):
            # Authenticate within the test clock.
            staff = self.app.test_client()
            self.login(staff)
            test_security.issue_code(staff)
            for _ in range(12):
                self.assertEqual(claim("bad").status_code,302)
            latest = test_security.issue_code(staff)
            limited = claim(latest)
            self.assertEqual(limited.status_code,429)
            self.assertEqual(limited.headers["Retry-After"],"60")
            for _ in range(10):
                latest = test_security.issue_code(staff)
            blocked = staff.post("/ops/action/table-code/1",data=dict(csrf=self.csrf(staff)))
            self.assertEqual(blocked.status_code,429)
            self.assertIn(latest,staff.get("/ops/floor").text)
        with patch("app.time",return_value=2000000060):
            self.assertEqual(claim(latest).status_code,302)

    def test_network_key_does_not_store_ip(self):
        c = self.client
        c.get("/ops/login")
        c.post("/ops/login", data=dict(csrf=self.csrf(c),password="wrong"),
               environ_base={"REMOTE_ADDR":"192.0.2.5"})
        with closing(sqlite3.connect(self.db)) as db:
            rows = db.execute("SELECT bucket FROM access_events").fetchall()
        self.assertEqual(len(rows),2)
        for key, in rows:
            self.assertRegex(key, r"^[a-f0-9]{64}$")
