"""Order tracker, kitchen station and staff board integration tests."""
import json
import re
import secrets
import sqlite3
import unittest
from contextlib import closing

import test_catalog


class OrderSyncTests(unittest.TestCase):
    setUp = test_catalog.MenuTests.setUp
    csrf = test_catalog.MenuTests.csrf
    begin_login = test_catalog.MenuTests.begin_login
    login = test_catalog.MenuTests.login
    start = test_catalog.MenuTests.start

    def place(self):
        cart = [dict(id=1, qty=1, size="Full", spice="Medium"),
                dict(id=5, qty=2, size="Regular", spice="Mild")]
        response = self.guest.post(self.path + "/order", data=dict(
            csrf=self.csrf(self.guest), visit=1, guests=2, request_id=secrets.token_urlsafe(),
            cart=json.dumps(cart)))
        self.assertEqual(response.status_code, 302)

    def act(self, action, **fields):
        response = self.client.post("/ops/action/" + action + "/1",
                                    data=dict(csrf=self.csrf(self.client), **fields))
        self.assertEqual(response.status_code, 302)

    def board(self, path, previous=None):
        client = self.guest if path.startswith("/t/") else self.client
        headers = {"X-Saffron-Poll": "1", "X-Order-Version": previous or ""}
        page = client.get(path, headers=headers)
        self.assertEqual(page.status_code, 200)
        version = re.search('data-order-version="([a-f0-9]+)"', page.text)[1]
        headers["X-Order-Version"] = version
        self.assertEqual(client.get(path, headers=headers).status_code, 204)
        return version, page.text

    def test_multi_station(self):
        self.start()
        track = self.path + "?view=orders"
        version, _ = self.board(track)
        self.place()
        menu = self.path + "?access=order&seat=seating-0&menu_since=0"
        self.assertEqual(self.guest.get(menu).headers["X-Active-Orders"], "1")

        def stage(label, old):
            current, html = self.board(track, old)
            self.assertIn('aria-current="step"><span>' + label + '</span>', html)
            self.assertIn('data-stage="' + label + '"', self.board("/ops/orders")[1])
            self.assertIn('class="table-state">' + label + '</strong>', self.client.get("/ops/floor").text)
            return current

        received = stage("Received", version)
        self.act("serve")
        self.act("send")
        self.act("send")
        preparing = stage("Preparing", received)
        kitchen, _ = self.board("/ops/kitchen")
        for station in ("Curry", "Drinks"):
            self.act("ticket", station=station, current="Queued")
            self.act("ticket", station=station, current="Queued")
            kitchen, html = self.board("/ops/kitchen", kitchen)
            self.assertIn('data-station="' + station + '" data-stage="Preparing"', html)
            self.act("ticket", station=station, current="Preparing")
            kitchen, html = self.board("/ops/kitchen", kitchen)
            if station == "Curry":
                self.assertIn("Waiting for other stations", html)
                self.act("serve")
                self.assertEqual(stage("Preparing", None), preparing)
        self.assertIn("Ready to serve", html)
        ready = stage("Ready", preparing)
        self.act("serve")
        self.act("serve")
        stage("Served", ready)
        self.assertNotIn("kds-ticket", self.board("/ops/kitchen", kitchen)[1])
        self.assertEqual(self.guest.get(menu).headers["X-Active-Orders"], "0")
        with closing(sqlite3.connect(self.db)) as db:
            balance, awarded = db.execute("SELECT m.balance,om.awarded FROM members m JOIN order_members om ON m.id=om.member_id").fetchone()
            self.assertGreater(awarded, 0)
            self.assertEqual(balance, awarded)

    def test_decline_and_access_revocation(self):
        self.start()
        self.place()
        path = self.path + "?view=orders"
        old, _ = self.board(path)
        self.act("decline")
        version, html = self.board(path, old)
        self.assertIn('data-stage="Declined"', html)
        self.assertNotIn("order-stepper", html)
        self.act("revoke-devices")
        response = self.guest.get(path, headers={"X-Saffron-Poll": "1", "X-Order-Version": version})
        self.assertEqual(response.status_code, 200)
        self.assertIn("Unlock ordering", response.text)
        self.assertNotIn("order-track", response.text)
