"""Security regressions with a fresh database and synthetic credentials."""
import json
import os
import re
import secrets
import sqlite3
import app as restaurant
from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import create_app, location_matches
from time import time
from threading import local


def mock_inbox(case):
    inbox = local()
    env = patch.dict(os.environ, STAFF_RECOVERY_EMAIL="owner@example.org", RESEND_API_KEY="test-only")
    mail = patch("app.send_staff_code", side_effect=lambda address, code: setattr(inbox, "code", code))
    env.start()
    case.addCleanup(env.stop)
    case.send = mail.start()
    case.addCleanup(mail.stop)
    return inbox


def verify(client, code):
    with client.session_transaction() as session:
        csrf = session["csrf"]
    return client.post("/ops/verify", data=dict(csrf=csrf, code=code))


def set_zone(path, value='{"latitude":10,"longitude":20,"radius":40}'):
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("DELETE FROM settings WHERE key='dining_zone'")
        if value is not None:
            conn.execute("INSERT INTO settings VALUES('dining_zone',?)", (value,))


def at_table():
    return dict(latitude=10, longitude=20, accuracy=5, located_at=int(restaurant.time()*1000))


def issue_code(staff, table=1):
    with staff.session_transaction() as session:
        csrf = session["csrf"]
    page = staff.post(f"/ops/action/table-code/{table}", data={"csrf": csrf}, follow_redirects=True)
    return re.search(fr'data-table-code="{table}">([0-9]{{8}})<', page.text)[1]


def check_in(staff, guest, path, table=1):
    guest.get(path)
    with guest.session_transaction() as session:
        csrf = session["csrf"]
    return guest.post(path + "/check-in", data=dict(**at_table(), csrf=csrf, code=issue_code(staff, table)))


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.inbox = mock_inbox(self)
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / "security.db"
        self.password = secrets.token_urlsafe(24)
        env = patch.dict(os.environ, RESTAURANT_PASSWORD=self.password, RESTAURANT_HTTPS="0")
        env.start()
        self.addCleanup(env.stop)
        self.app = create_app(self.db)
        self.app.testing = True
        set_zone(self.db)
        self.client = self.app.test_client()

    def csrf(self, client):
        with client.session_transaction() as s:
            return s["csrf"]

    def begin_login(self, client, password=None):
        client.get("/ops/login")
        return client.post("/ops/login", data={"csrf": self.csrf(client),
                                               "password": password or self.password})

    def login(self, client, password=None):
        response = self.begin_login(client, password)
        if response.location == "/ops/verify":
            return verify(client, self.inbox.code)
        return response

    def test_menu_cache_keeps_table_access_private(self):
        self.login(self.client)
        guest, other = self.app.test_client(), self.app.test_client()
        path = guest.get("/m/1").location
        check_in(self.client, guest, path)
        admitted = guest.get(path)
        self.assertIn('data-plus', admitted.text)
        self.assertEqual(admitted.cache_control.no_store, True)
        for page in (other.get(path), guest.get("/m/2", follow_redirects=True)):
            self.assertIn('class="dish-photo"', page.text)
            self.assertNotIn('data-plus', page.text)
            self.assertNotIn('id="open-basket"', page.text)
        self.assertNotIn(self.csrf(guest), other.get(path).text)
        set_zone(self.db, None)
        self.assertNotIn('data-plus', guest.get(path).text)

    def test_public_photo_cache(self):
        # Production photos are unpacked from web.zip during the Docker build.
        self.app.static_folder = self.temp.name
        Path(self.temp.name, "sample.webp").write_bytes(b"sample")
        with self.client.get("/static/sample.webp") as photo:
            self.assertEqual(photo.status_code, 200)
            self.assertEqual(photo.cache_control.max_age, 86400)

    def test_email_required_and_code_single_use(self):
        c = self.client
        self.begin_login(c, "incorrect")
        self.send.assert_not_called()
        self.assertEqual(self.begin_login(c).location, "/ops/verify")
        code = self.inbox.code
        self.send.assert_called_once_with("owner@example.org", code)
        self.assertRegex(code, r"^[0-9]{6}$")
        self.assertNotIn(code, c.get("/ops/verify").text)
        self.assertEqual(c.get("/ops/floor").location, "/ops/login")
        self.assertEqual(c.post("/ops/demo", data=dict(csrf=self.csrf(c))).location, "/ops/login")
        previous = c.get_cookie("session").value
        self.assertEqual(verify(c, code).location, "/ops/floor")
        self.assertEqual(c.get("/ops/floor").status_code, 200)
        c.set_cookie("session", previous)
        self.assertEqual(verify(c, code).location, "/ops/login")

    def test_email_trust_fixed_deadline_and_password_required(self):
        c = self.client
        with patch("app.time", return_value=100000) as clock:
            self.login(c)
            cookie = c.get_cookie("staff_browser", path="/ops")
            self.assertTrue(cookie.http_only)
            self.assertEqual(cookie.max_age, 86400)
            c.post("/ops/logout", data=dict(csrf=self.csrf(c)))
            page = c.get("/ops/login").text
            self.assertIn("Forget this browser", page)
            self.assertIn("24h 00m 00s", page)
            self.assertNotIn("verification-time.js", self.app.test_client().get("/ops/login").text)
            clock.return_value += 3661
            self.assertIn("22h 58m 59s", c.get("/ops/login").text)
            self.assertEqual(self.begin_login(c, "wrong").status_code, 200)
            self.assertEqual(c.get("/ops/orders").location, "/ops/login")
            clock.return_value += 86399 - 3661
            self.assertIn("00h 00m 01s", c.get("/ops/login").text)
            self.assertEqual(self.begin_login(c).location, "/ops/floor")
            self.assertEqual(self.send.call_count, 1)
            self.assertEqual(c.get("/ops/orders").status_code, 200)
            clock.return_value += 1
            self.assertEqual(c.get("/ops/orders").location, "/ops/login")
            expired = c.get("/ops/login").text
            self.assertNotIn("verification-time.js", expired)
            self.assertIn("Send email code", expired)
            self.assertEqual(self.begin_login(c).location, "/ops/verify")
            self.assertEqual(self.send.call_count, 2)

    def test_dashboard_email_timer_in_live_and_demo_views(self):
        c = self.client
        with patch("app.time", return_value=100000) as clock:
            self.login(c)
            clock.return_value += 125
            for tab in ("floor", "orders", "kitchen", "payments", "rewards", "password", "tables", "location"):
                page = c.get("/ops/" + tab)
                self.assertEqual(page.status_code, 200)
                self.assertIn("23h 57m 55s", page.text)
            demo = c.post("/ops/demo", data=dict(csrf=self.csrf(c), mode="multi"), follow_redirects=True)
            self.assertIn("23h 57m 55s", demo.text)
            c.post("/ops/logout", data=dict(csrf=self.csrf(c)))
            self.assertNotIn("staff-verification", self.app.test_client().get("/m/1", follow_redirects=True).text)
            self.assertEqual(self.send.call_count, 1)

    def test_shared_and_forgotten_browsers(self):
        c = self.client
        self.login(c)
        cookie = c.get_cookie("staff_browser", path="/ops")
        c.get("/ops/login")
        c.post("/ops/login", data=dict(action="forget", csrf=self.csrf(c)))
        self.assertIsNone(c.get_cookie("staff_browser", path="/ops"))
        c.set_cookie("staff_browser", cookie.value, path="/ops")
        self.assertEqual(self.begin_login(c).location, "/ops/verify")
        result = c.post("/ops/verify", data=dict(csrf=self.csrf(c), code=self.inbox.code, shared="yes"))
        self.assertEqual(result.location, "/ops/floor")
        self.assertIsNone(c.get_cookie("staff_browser", path="/ops"))
        self.assertIn("Email code at next sign-in", c.get("/ops/floor").text)
        self.assertEqual(self.begin_login(c).location, "/ops/verify")

    def test_trust_revoked_for_other_devices_and_changed_email(self):
        c, other = self.client, self.app.test_client()
        self.login(c)
        self.assertEqual(self.begin_login(other).location, "/ops/verify")
        verify(other, self.inbox.code)
        c.post("/ops/sign-out-others", data=dict(csrf=self.csrf(c), password=self.password))
        self.assertEqual(self.begin_login(other).location, "/ops/verify")
        self.assertEqual(self.begin_login(c).location, "/ops/floor")
        with patch.dict(os.environ, STAFF_RECOVERY_EMAIL="new@example.org"):
            self.assertEqual(self.begin_login(c).location, "/ops/verify")

    def test_code_resend_expiry_and_attempts(self):
        c = self.client
        with patch("app.time", return_value=100000) as clock, patch("app.secrets.randbelow", side_effect=[8, 9, 10]):
            self.begin_login(c)
            def resend():
                return c.post("/ops/verify", data=dict(csrf=self.csrf(c), action="resend"))
            resend()
            self.assertEqual(self.send.call_count, 1)
            clock.return_value += 60
            resend()
            self.assertEqual(self.inbox.code, "000009")
            self.assertEqual(verify(c, "000008").location, "/ops/verify")
            for _ in range(4):
                verify(c, "000000")
            self.assertEqual(verify(c, "000009").location, "/ops/login")
            self.begin_login(c)
            clock.return_value += 300
            self.assertEqual(verify(c, self.inbox.code).location, "/ops/login")

    def test_missing_or_failed_mail_keeps_dashboard_locked(self):
        with patch.dict(os.environ, RESEND_API_KEY=""):
            self.assertEqual(self.begin_login(self.client).status_code, 503)
            self.send.assert_not_called()
        self.send.side_effect = OSError("delivery failed")
        with self.assertLogs(self.app.logger, level="ERROR"):
            self.assertEqual(self.begin_login(self.client).status_code, 503)
        self.assertEqual(self.client.get("/ops/floor").location, "/ops/login")

    def test_sign_out_others_revokes_pending_code(self):
        self.login(self.client)
        other = self.app.test_client()
        self.begin_login(other)
        self.client.post("/ops/sign-out-others", data=dict(csrf=self.csrf(self.client), password=self.password))
        self.assertEqual(verify(other, self.inbox.code).location, "/ops/login")

    def test_customer_date_filters_match_excel_in_india_time(self):
        from datetime import datetime
        from io import BytesIO
        from zipfile import ZipFile

        def stamp(value):
            return int(datetime.fromisoformat(value + "+05:30").timestamp())

        staff = self.client
        path = "/ops/customers"
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("INSERT INTO visits(table_id,opened) VALUES(1,1)")
            conn.execute("INSERT INTO reviews VALUES(1,5,'LegacyJune',?)", (stamp("2026-06-30T23:59:59"),))
            for name, recorded in (("JulyStart", "2026-07-01T00:00:00"),
                                   ("SundayEnd", "2026-07-05T23:59:59"),
                                   ("MondayStart", "2026-07-06T00:00:00"),
                                   ("YesterdayEnd", "2026-07-07T23:59:59"),
                                   ("TodayStart", "2026-07-08T00:00:00"),
                                   ("TomorrowStart", "2026-07-09T00:00:00")):
                conn.execute("INSERT INTO members(id) VALUES(?)", (name,))
                conn.execute("""INSERT INTO guest_records(visit_id,member_id,guest_name,created,reviewed)
                                VALUES(1,?,?,1,?)""", (name, name, stamp(recorded)))
        names = ["LegacyJune", "JulyStart", "SundayEnd", "MondayStart", "YesterdayEnd", "TodayStart", "TomorrowStart"]
        with patch("app.time", return_value=stamp("2026-07-08T01:00:00")):
            self.login(staff)
            for period, expected in (("today", names[5:6]), ("week", names[3:6]), ("month", names[1:6]),
                                     ("custom", names[:3]), ("all", names)):
                data = dict(csrf=self.csrf(staff), period=period, start="2026-06-30", end="2026-07-05")
                page = staff.post(path, data=data)
                self.assertEqual([n for n in names if n in page.text], expected)
                with staff.post(path + "/export.xlsx", data=data) as response:
                    with ZipFile(BytesIO(response.data)) as workbook:
                        sheet = workbook.read("xl/worksheets/sheet1.xml").decode()
                    self.assertEqual([n for n in names if n in sheet], expected)
            for invalid in (dict(period="unknown"), dict(period="custom"),
                            dict(period="custom", start="2026-07-08", end="2026-07-07")):
                result = staff.post(path + "/export.xlsx", data=dict(csrf=self.csrf(staff), **invalid))
                self.assertEqual(result.status_code, 400)

    def test_customer_excel_download(self):
        from io import BytesIO
        from zipfile import ZipFile
        from xml.etree import ElementTree

        staff = self.client
        path = "/ops/customers/export.xlsx"
        staff.get("/ops/login")
        self.assertEqual(staff.post(path, data=dict(csrf=self.csrf(staff))).location, "/ops/login")
        self.login(staff)
        self.assertEqual(staff.post(path).status_code, 400)
        self.assertIn("Export to Excel", staff.get("/ops/customers").text)
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("INSERT INTO visits(table_id,opened) VALUES(1,1)")
            conn.execute("INSERT INTO reviews VALUES(1,4,'Earlier feedback',1)")
            for n in range(30):
                conn.execute("INSERT INTO members(id) VALUES(?)", (str(n),))
                conn.execute("""INSERT INTO guest_records(visit_id,member_id,guest_name,mobile,created,stars,note)
                                VALUES(1,?,?,?,?,5,?)""", (str(n), f"Guest {n}", "+910001234567" if n else
                                "0012345678", n + 2, "=1+2" if n else "{=3+4}"))

        def download(url):
            with staff.post(url, data=dict(csrf=self.csrf(staff), search="unmatched")) as result:
                self.assertEqual(result.status_code, 200)
                self.assertTrue(result.cache_control.no_store)
                self.assertIn(".xlsx", result.headers["Content-Disposition"])
                with ZipFile(BytesIO(result.data)) as workbook:
                    return ElementTree.fromstring(workbook.read("xl/worksheets/sheet1.xml"))

        sheet = download(path)
        self.assertEqual(len(sheet.findall(".//{*}row")), 32)
        self.assertFalse(sheet.findall(".//{*}f"))
        values = [v.text for v in sheet.findall(".//{*}t")]
        for text in ("0012345678", "+910001234567", "=1+2", "{=3+4}", "Earlier feedback", "Guest 29"):
            self.assertIn(text, values)
        demo = staff.post("/ops/demo", data=dict(csrf=self.csrf(staff), mode="multi"), follow_redirects=True)
        prefix = demo.request.path.split("/ops/")[0]
        page = staff.get(prefix + "/ops/customers").text
        self.assertIn(prefix + path, page)
        csrf = re.search(r'name="csrf" value="([^"]+)"', page)[1]
        with staff.post(prefix + path, data=dict(csrf=csrf)) as result:
            self.assertIn("Demo-Customers", result.headers["Content-Disposition"])
            with ZipFile(BytesIO(result.data)) as workbook:
                self.assertNotIn(b"Guest 29", workbook.read("xl/worksheets/sheet1.xml"))
        staff.post("/ops/logout", data=dict(csrf=self.csrf(staff)))

    def test_private_guest_records_and_individual_reviews(self):
        staff, a, b = self.client, self.app.test_client(), self.app.test_client()
        self.login(staff)
        path = a.get("/m/1").location
        check_in(staff, a, path)
        check_in(staff, b, path)
        def post(c, url, **data):
            return c.post(url, data=dict(csrf=self.csrf(c), **data)).status_code
        order = dict(visit="1", guests=2, request_id=secrets.token_urlsafe(), guest_name="Asha",
                     cart=json.dumps([dict(id=1, qty=1, size="Full", spice="Mild", notes="")]), **at_table())
        self.assertEqual(post(a, path+"/order", mobile="invalid", **order), 400)
        self.assertEqual(post(a, path+"/order", mobile="+91 90000 00001", **order), 302)
        self.assertEqual(post(staff, "/ops/action/send/1"), 302)
        for status in ("Queued", "Preparing"):
            self.assertEqual(post(staff, "/ops/action/ticket/1", station=restaurant.MENU[1][6], current=status), 302)
        self.assertEqual(post(staff, "/ops/action/serve/1"), 302)
        self.assertEqual(post(a, path+"/review", visit="1", stars=5, note="Loved paneer"), 302)
        self.assertEqual(post(a, path+"/review", visit="1", stars=1, note="Overwrite"), 302)
        self.assertEqual(post(b, path+"/review", visit="1", stars=4, note="Nice <food>", guest_name="Ria"), 302)
        bill = b.get(path+"?view=bill").text
        self.assertNotIn("Loved paneer", bill)
        self.assertNotIn("9000000001", bill)
        self.assertEqual(b.get("/ops/customers").location, "/ops/login")
        desk = staff.get("/ops/customers").text
        for value in ("Asha", "+919000000001", "Loved paneer", "Nice &lt;food&gt;", "Ria"):
            self.assertIn(value, desk)
        self.assertNotIn("Overwrite", desk)
        self.assertEqual(desk.count('class="payment-main-row"'), 2)
        found = staff.post("/ops/customers", data=dict(csrf=self.csrf(staff), search="90000 00001")).text
        self.assertIn("Asha", found)
        self.assertNotIn("Nice &lt;food&gt;", found)
        self.assertIn("Loved paneer", staff.get("/ops/floor").text)

    def test_card_offer_split_cap_and_receipt(self):
        self.assertEqual(restaurant.card_saving(640, 1, 1, []), 64)
        self.assertEqual(restaurant.card_saving(4800, 1, 1, []), 200)
        self.assertEqual(restaurant.card_saving(640, 2, 2, [
            dict(part=1, method="Cash", discount=0)]), 32)
        staff, guest = self.client, self.app.test_client()
        self.login(staff)
        path = guest.get("/m/1").location
        check_in(staff, guest, path)
        def post(client, url, **fields):
            result = client.post(url, data=dict(csrf=self.csrf(client), **fields))
            self.assertEqual(result.status_code, 302)
        post(guest, path+"/order", visit="1", guests=3, request_id=secrets.token_urlsafe(),
             cart=json.dumps([dict(id=1, qty=10, size="Full", spice="Mild", notes="")]), **at_table())
        post(staff, "/ops/action/send/1")
        for status in ("Queued", "Preparing"):
            post(staff, "/ops/action/ticket/1", station=restaurant.MENU[1][6], current=status)
        post(staff, "/ops/action/serve/1")
        self.assertIn("10% off", guest.get(path+"?view=bill").text)
        def pay(part, method, amount):
            post(guest, path+"/pay", visit="1", split=3, part=part, method=method,
                 tip=10, quoted_amount=amount, discount=9999)
        pay(1, "Card", 1067)
        pay(2, "Card", 1066)
        self.assertIn("The amount changed", guest.get(path+"?view=bill").text)
        pay(2, "Card", 1080)
        pay(3, "Cash", 1173)
        with closing(sqlite3.connect(self.db)) as conn:
            self.assertEqual(conn.execute("SELECT amount,discount FROM payments ORDER BY part").fetchall(),
                             [(1067,107),(1080,93),(1173,0)])
        self.assertIn("₹3,320", guest.get(path+"?view=bill").text)
        self.assertIn("Saved ₹107", staff.get("/ops/payments").text)
        post(staff, "/ops/action/confirm/1", source="payments")
        receipt = staff.get("/ops/payments/1/receipt").text
        self.assertIn("−₹107", receipt)
        self.assertIn("₹1,067", receipt)

    def test_demo_full_service_isolated_from_live(self):
        set_zone(self.db, None)
        c = self.client
        self.login(c)
        live = self.csrf(c)
        self.assertIn("Start demo", c.get("/ops/floor").text)
        menu = c.post("/ops/demo", data=dict(csrf=live), follow_redirects=True)
        path = menu.request.path
        self.assertTrue(path.startswith("/demo/"), path)
        prefix = path.split("/t/")[0]
        self.assertNotIn("location.js", menu.text)
        self.assertIn('action="' + path + '/check-in"', menu.text)
        code = re.search(r'name="code" value="(\d{8})"', menu.text)[1]
        csrf = re.search(r'name="csrf" value="([^"]+)"', menu.text)[1]
        self.assertNotEqual(csrf, live)
        self.assertEqual(c.post("/ops/action/close/1", data=dict(csrf=csrf)).status_code, 400)
        other = self.app.test_client()
        self.assertEqual(other.get(path).location, "/ops/login")
        self.login(other)
        self.assertNotIn(code, other.get(path).text)
        self.assertEqual(c.get(prefix+"/ops/location").status_code, 404)

        def post(url, **values):
            r = c.post(url, data=dict(csrf=csrf, **values))
            self.assertEqual(r.status_code, 302, r.text[:250])
            self.assertTrue(r.location.startswith(prefix+"/"), r.location)
            return c.get(r.location).text

        self.assertIn('id="open-basket"', post(path+"/check-in", code=code))
        post(path+"/order", visit="1", guests=2, request_id=secrets.token_urlsafe(),
             cart=json.dumps([dict(id=1, qty=2, size="Full", spice="Mild", notes="Demo test")]))
        for page in ("floor", "orders", "kitchen", "payments", "rewards", "customers"):
            html = c.get(prefix+"/ops/"+page).text
            self.assertIn('class="demo-strip"', html)
            self.assertNotIn('action="/ops/action/', html)
        self.assertIn("Demo test", c.get(prefix+"/ops/orders").text)
        actions = prefix + "/ops/action/"
        post(actions+"send/1")
        for status in ("Queued", "Preparing"):
            post(actions+"ticket/1", station=restaurant.MENU[1][6], current=status)
        post(actions+"serve/1")
        post(path+"/pay", visit="1", split=1, method="Cash", payer="Demo guest")
        post(actions+"confirm/1", source="payments")
        self.assertIn("DEMO · No payment collected", c.get(prefix+"/ops/payments/1/receipt").text)
        post(actions+"close/1")
        self.assertEqual(c.post(prefix+"/exit", data=dict(csrf=csrf)).location, "/ops/floor")
        self.assertNotIn("demo-strip", c.get(path).text)
        self.assertIn("Ordering paused", c.get("/ops/floor").text)
        with closing(sqlite3.connect(self.db)) as conn:
            for table in ("orders", "visits", "payments", "table_codes", "table_devices"):
                self.assertEqual(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)

    @patch.dict(os.environ, RESTAURANT_PUBLIC_URL="https://saffron-house-2kro.onrender.com")
    def test_two_device_demo(self):
        set_zone(self.db, None)
        staff, phone = self.client, self.app.test_client()
        self.login(staff)
        floor = staff.post("/ops/demo", data=dict(csrf=self.csrf(staff), mode="phone"),
                           follow_redirects=True)
        prefix = floor.request.path.split("/ops/")[0]
        def form_token(page):
            return re.search(r'name="csrf" value="([^"]+)"', page.text)[1]
        def invitation(page):
            return re.search(r'readonly value="https://[^/]+(/demo/[^"]+/join/[^"]+)"', page.text)[1]
        link = invitation(floor)
        csrf = form_token(floor)
        self.assertIn(restaurant.qr_svg(os.environ["RESTAURANT_PUBLIC_URL"]+link), floor.text)
        with patch("app.time", return_value=time()+305):
            self.assertEqual(phone.get(link).status_code, 410)
        staff.post(prefix+"/pair/1", data=dict(csrf=csrf))
        replacement = staff.post(prefix+"/pair/2", data=dict(csrf=csrf), follow_redirects=True)
        self.assertEqual(phone.get(link).status_code, 410)
        link = re.findall(r'readonly value="https://[^/]+(/demo/[^"]+/join/[^"]+)"', replacement.text)[1]
        join = phone.get(link)
        self.assertIn("Table 02", join.text)
        token = form_token(join)
        self.assertEqual(phone.post(link).status_code, 400)
        menu = phone.post(link, data=dict(csrf=token), follow_redirects=True)
        path = menu.request.path
        self.assertIn('id="open-basket"', menu.text)
        self.assertNotIn("location.js", menu.text)
        self.assertNotIn("/ops/", menu.text)
        self.assertEqual(self.app.test_client().get(link).status_code, 410)
        self.assertEqual(phone.get(prefix+"/ops/orders").location, "/ops/login")
        self.assertEqual(phone.post(prefix+"/exit", data=dict(csrf=token)).location, "/ops/login")
        first = staff.get(prefix+"/m/1").location
        self.assertEqual(phone.get(first).status_code, 410)
        order = dict(csrf=token, visit="1", guests=1, request_id=secrets.token_urlsafe(),
                     cart=json.dumps([dict(id=1, qty=1, size="Full", spice="Hot", notes="Phone demo")]))
        self.assertEqual(phone.post(path+"/order", data=order).status_code, 302)
        self.assertIn("Phone demo", staff.get(prefix+"/ops/orders").text)
        self.assertNotIn("Phone demo", staff.get("/ops/orders").text)
        def action(name, **values):
            self.assertEqual(staff.post(prefix+"/ops/action/"+name, data=dict(csrf=csrf, **values)).status_code, 302)
        action("send/1")
        for status in ("Queued", "Preparing"):
            action("ticket/1", station=restaurant.MENU[1][6], current=status)
        action("serve/1")
        self.assertIn("Phone demo", phone.get(path+"?view=bill").text)
        self.assertEqual(phone.post(path+"/pay", data=dict(csrf=token, visit="1", split=1,
                                                           method="UPI", payer="Phone guest")).status_code, 302)
        self.assertIn("Phone guest", staff.get(prefix+"/ops/payments").text)
        action("confirm/1", source="payments")
        action("revoke-devices/1")
        self.assertEqual(phone.post(path+"/order", data=order).status_code, 410)
        new_link = invitation(staff.post(prefix+"/pair/1", data=dict(csrf=csrf), follow_redirects=True))
        staff.post(prefix+"/exit", data=dict(csrf=csrf))
        self.assertEqual(phone.get(new_link).status_code, 410)
        self.assertEqual(phone.get(path).status_code, 410)
        self.assertIn("Ordering paused", staff.get("/ops/floor").text)

    @patch.dict(os.environ, RESTAURANT_PUBLIC_URL="https://saffron-house-2kro.onrender.com")
    def test_six_demo_tables_concurrent_orders(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        set_zone(self.db, None)
        staff = self.client
        self.login(staff)
        floor = staff.post("/ops/demo", data=dict(csrf=self.csrf(staff), mode="multi"),
                           follow_redirects=True)
        prefix = floor.request.path.split("/ops/")[0]
        def token(page):
            return re.search(r'name="csrf" value="([^"]+)"', page.text)[1]
        def links(page):
            return re.findall(r'readonly value="https://[^/]+(/demo/[^"]+/join/[^"]+)"', page.text)
        urls = links(floor)
        self.assertEqual(len(set(urls)), 6)
        for url in urls:
            self.assertIn(restaurant.qr_svg(os.environ["RESTAURANT_PUBLIC_URL"]+url), floor.text)
        csrf = token(floor)
        refreshed = staff.post(prefix+"/pair/3", data=dict(csrf=csrf), follow_redirects=True)
        self.assertEqual(links(refreshed)[:2], urls[:2])
        self.assertEqual(links(refreshed)[3:], urls[3:])
        self.assertEqual(self.app.test_client().get(urls[2]).status_code, 410)
        ready = Barrier(6, timeout=15)
        def diner(pair):
            number, url = pair
            phone = self.app.test_client()
            join = phone.get(url)
            self.assertIn(f"Table {number:02d}", join.text)
            form = token(join)
            path = phone.post(url, data=dict(csrf=form)).location
            self.assertIn('id="open-basket"', phone.get(path).text)
            ready.wait()
            data = dict(csrf=form, visit="seating-0", guests=1, request_id=secrets.token_urlsafe(),
                        cart=json.dumps([dict(id=1, qty=1, size="Full", spice="Hot", notes=f"Diner {number}")]))
            self.assertEqual(phone.post(path+"/order", data=data).status_code, 302)
            return phone, path
        with ThreadPoolExecutor(max_workers=6) as pool:
            guests = list(pool.map(diner, enumerate(links(refreshed), 1)))
        desk = staff.get(prefix+"/ops/orders").text
        for n, (phone, path) in enumerate(guests, 1):
            self.assertIn(f"Diner {n}", desk)
            self.assertIn(f">T{n:02d}</span>", desk)
            self.assertEqual(re.findall(r"Diner [1-6]", phone.get(path+"?view=orders").text), [f"Diner {n}"])
            self.assertEqual(phone.get(guests[n % 6][1]).status_code, 410)
        self.assertNotIn("Diner ", staff.get("/ops/orders").text)
        self.assertIn("6 connected", staff.get(prefix+"/ops/floor").text)
        extra = staff.post(prefix+"/pair/1", data=dict(csrf=csrf), follow_redirects=True)
        link = links(extra)[0]
        another = self.app.test_client()
        self.assertEqual(another.post(link, data=dict(csrf=token(another.get(link)))).location, guests[0][1])
        self.assertIn("7 connected", staff.get(prefix+"/ops/floor").text)
        staff.post(prefix+"/exit", data=dict(csrf=csrf))
        for phone, path in guests:
            self.assertEqual(phone.get(path).status_code, 410)

    @patch.dict(os.environ, RESTAURANT_PUBLIC_URL="https://saffron-house-2kro.onrender.com")
    def test_demo_qr_renewal(self):
        staff, phone = self.client, self.app.test_client()
        self.login(staff)
        def links(page):
            return re.findall(r'readonly value="https://[^/]+(/demo/[^"]+/join/[^"]+)"', page.text)
        def csrf(page):
            return re.search(r'name="csrf" value="([^"]+)"', page.text)[1]
        start = int(time())
        with patch("app.time", return_value=start) as clock:
            floor = staff.post("/ops/demo", data=dict(csrf=self.csrf(staff), mode="multi"), follow_redirects=True)
            route = floor.request.path
            prefix = route.split("/ops/")[0]
            first = links(floor)
            self.assertEqual(floor.text.count('data-qr-seconds="300"'), 6)
            key = csrf(phone.get(first[0]))
            menu = phone.post(first[0], data=dict(csrf=key)).location
            self.assertEqual(phone.get(first[0]).status_code, 410)
            clock.return_value = start + 299
            self.assertEqual(links(staff.get(route)), first[1:])
            clock.return_value = start + 300
            second = links(staff.get(route))
            self.assertEqual(len(set(second)), 6)
            self.assertFalse(set(first) & set(second))
            self.assertEqual(links(staff.get(route)), second)
            self.assertEqual(phone.get(first[1]).status_code, 410)
            self.assertEqual(phone.get(second[1]).status_code, 200)
            order = dict(csrf=key, visit="1", guests=1, request_id=secrets.token_urlsafe(),
                         cart=json.dumps([dict(id=1, qty=1, size="Full", spice="Hot", notes="After refresh")]))
            self.assertEqual(phone.post(menu+"/order", data=order).status_code, 302)
            clock.return_value = start + 600
            third = links(staff.get(route))
            self.assertFalse(set(second) & set(third))
            self.assertIn("After refresh", staff.get(prefix+"/ops/orders").text)
            self.assertIn("After refresh", phone.get(menu+"?view=orders").text)
            staff.post(prefix+"/ops/action/revoke-devices/1", data=dict(csrf=csrf(floor)))
            clock.return_value = start + 900
            self.assertEqual(len(links(staff.get(route))), 5)
            self.assertEqual(phone.get(menu).status_code, 410)
            staff.post(prefix+"/exit", data=dict(csrf=csrf(floor)))

    def test_payment_history_is_bounded_and_pages_keep_item_details(self):
        self.login(self.client)
        with closing(sqlite3.connect(self.db)) as conn, conn:
            for i in range(1, 32):
                conn.execute("INSERT INTO visits(id,table_id,opened,closed,split) VALUES(?,1,1,2,1)", (i,))
                conn.execute("INSERT INTO payments(visit_id,part,amount,method,confirmed,payer) VALUES(?,1,100,'Cash',2,?)",
                             (i, f"Guest-{i:02d}"))
                conn.execute("INSERT INTO orders(id,visit_id,guests,status,created,request_id) VALUES(?,?,1,'Served',1,?)",
                             (i, i, str(i)))
                conn.execute("""INSERT INTO items(order_id,dish,size,spice,notes,qty,unit,station)
                             VALUES(?,'Paneer','Full','Mild',?,1,100,'Curry')""", (i, f"Note-{i:02d}"))
        first = self.client.get("/ops/payments").text
        self.assertEqual(first.count('class="payment-main-row"'), 30)
        self.assertIn("Note-31", first)
        self.assertNotIn("Note-01", first)
        self.assertIn("/ops/payments?page=2", first)
        second = self.client.get("/ops/payments?page=2").text
        self.assertEqual(second.count('class="payment-main-row"'), 1)
        self.assertIn("Note-01", second)
        self.assertNotIn("Note-31", second)

    def test_busy_database_returns_retry_instead_of_crashing(self):
        error = sqlite3.OperationalError("temporary lock")
        error.sqlite_errorcode = sqlite3.SQLITE_BUSY
        with patch("app.sqlite3.connect", side_effect=error), self.assertLogs(self.app.logger, level="WARNING"):
            busy = self.client.get("/customers")
        self.assertEqual(busy.status_code, 503)
        self.assertEqual(busy.headers["Retry-After"], "5")
        self.assertEqual(self.client.get("/customers").status_code, 200)

    def test_form_requires_session_and_valid_token(self):
        for value in ["", "~", "invalid", "é"]:
            self.assertEqual(self.client.post("/ops/login", data={"csrf": value}).status_code, 400)
        self.assertEqual(self.client.get("/ops/payments").location, "/ops/login")

    def test_location_bounds_and_freshness(self):
        zone = dict(latitude=10, longitude=20, radius=40)
        point = dict(latitude=10, longitude=20, accuracy=5, located_at=100000)
        self.assertTrue(location_matches(zone, point, 100))
        for change in [dict(latitude=10.001), dict(longitude=20.001),
                       dict(latitude=10.0003, accuracy=10), dict(latitude="nan"),
                       dict(longitude="inf"), dict(accuracy=0), dict(accuracy=-4),
                       dict(accuracy=51), dict(located_at=39000), dict(located_at=120000)]:
            self.assertFalse(location_matches(zone, {**point, **change}, 100))
        self.assertFalse(location_matches(zone, {}, 100))

    def test_missing_or_invalid_zone_blocks_existing_access(self):
        staff, guest = self.app.test_client(), self.client
        self.login(staff)
        path = guest.get("/m/1").location
        check_in(staff, guest, path)
        code = issue_code(staff)
        for value in (None, "invalid", "{}", '{"latitude":10,"longitude":20,"radius":999}'):
            set_zone(self.db, value)
            self.assertIn("Ordering paused", guest.get(path).text)
            for action in ("check-in", "order", "redeem"):
                data = dict(**at_table(), code=code, csrf=self.csrf(guest))
                response = guest.post(path+"/"+action, data=data)
                self.assertEqual(response.status_code, 403)
                self.assertIn("Ordering paused", response.text)
        trial = staff.get("/ops/location?test=1")
        self.assertIn("Allowed", trial.text)
        self.assertEqual(trial.text.count("Blocked"), 2)
        self.assertIn("Ordering paused", guest.get(path).text)

    def test_location_setup_and_repeat_verification(self):
        staff, guest = self.app.test_client(), self.client
        self.login(staff)
        path = guest.get("/m/1").location
        check_in(staff, guest, path)
        self.assertEqual(guest.get("/ops/location").location, "/ops/login")
        config = dict(csrf=self.csrf(staff), latitude=10, longitude=20, radius=40,
                      current_password=self.password)
        for bad in [dict(current_password="incorrect"), dict(radius=999), dict(latitude="NaN")]:
            failed = staff.post("/ops/location", data={**config, **bad})
            self.assertEqual(failed.status_code, 422)
            self.assertIn("Save unconfirmed", failed.text)
            self.assertIn('id="open-basket"', guest.get(path).text)
        saved = staff.post("/ops/location", data=config, follow_redirects=True)
        self.assertIn("Location saved and verified", saved.text)
        self.assertIn("Location checks active", saved.text)
        self.assertIn("geolocation=(self)", saved.headers["Permissions-Policy"])
        menu = guest.get(path)
        self.assertIn("location.js", menu.text)
        self.assertIn('id="check-in"', menu.text)
        self.assertIn("geolocation=(self)", menu.headers["Permissions-Policy"])
        self.assertIn("geolocation=()", guest.get("/customers").headers["Permissions-Policy"])
        point = dict(latitude=10, longitude=20, accuracy=5, located_at=int(time()*1000))
        outside = {**point, "latitude": 10.01}
        data = dict(csrf=self.csrf(guest), code=issue_code(staff))
        for pos in [{}, outside]:
            self.assertEqual(guest.post(path+"/check-in", data={**data, **pos}).status_code, 403)
        self.assertEqual(guest.post(path+"/check-in", data={**data, **point}).status_code, 302)
        cart = dict(csrf=self.csrf(guest), visit="seating-0", guests=1, request_id=secrets.token_urlsafe(),
                    cart=json.dumps([dict(id=1, qty=1, size="Full", spice="Mild")]))
        for action in ("order", "redeem"):
            for pos in [{}, outside]:
                self.assertEqual(guest.post(path+"/"+action, data={**cart, **pos}).status_code, 403)
        self.assertEqual(guest.post(path+"/order", data={**cart, **point}).status_code, 302)

    def test_background_refresh_does_not_extend_staff_session(self):
        with patch("app.time", return_value=100000) as clock:
            self.login(self.client)
            for elapsed in (100, 900, 1799, 1800):
                clock.return_value = 100000 + elapsed
                response = self.client.get("/ops/orders", headers={"X-Saffron-Poll": "1"})
                self.assertEqual(response.status_code, 200 if elapsed < 1800 else 302)
            self.assertEqual(response.location, "/ops/login")

    def test_sign_out_other_devices(self):
        staff, other = self.client, self.app.test_client()
        self.login(other)
        self.login(staff)
        self.assertIn("Other staff sessions · 1", staff.get("/ops/password").text)
        action = "/ops/sign-out-others"
        data = dict(csrf=self.csrf(staff), password="incorrect")
        staff.post(action, data=data)
        self.assertEqual(other.get("/ops/orders").status_code, 200)
        data["password"] = self.password
        response = staff.post(action, data=data, follow_redirects=True)
        self.assertIn("Other staff sessions · 0", response.text)
        self.assertEqual(other.get("/ops/payments").location, "/ops/login")
        self.assertEqual(staff.get("/ops/floor").status_code, 200)

    def test_form_provenance_and_shape(self):
        from werkzeug.datastructures import MultiDict
        c = self.client
        c.get("/ops/login")
        data = dict(csrf=self.csrf(c), password=self.password)
        for header in ({"Origin":"https://other.example"}, {"Origin":"null"},
                       {"Sec-Fetch-Site":"cross-site"}, {"Sec-Fetch-Site":"same-site"}):
            self.assertEqual(c.post("/ops/login", data=data, headers=header).status_code, 403)
        duplicate = MultiDict(list(data.items()) + [("csrf", data["csrf"])])
        self.assertEqual(c.post("/ops/login", data=duplicate).status_code, 400)
        self.assertEqual(c.post("/ops/login", json=data).status_code, 415)
        self.assertEqual(c.post("/ops/login", data=data, headers={"Origin":"http://localhost",
                         "Sec-Fetch-Site":"same-origin"}).location, "/ops/verify")
        self.assertEqual(verify(c, self.inbox.code).location, "/ops/floor")
        page = c.get("/ops/tables")
        self.assertEqual(page.headers["Cross-Origin-Resource-Policy"], "same-origin")
        self.assertIn("object-src 'none'", page.headers["Content-Security-Policy"])
        self.assertIn("noindex", page.headers["X-Robots-Tag"])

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

        self.assertEqual(self.begin_login(other, new).location, "/ops/verify")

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
        staff = self.app.test_client()
        self.login(staff)
        check_in(staff, self.client, path)
        data = dict(**at_table(), csrf=self.csrf(self.client), visit="seating-0", guests=1,
                    cart=json.dumps([dict(id=1, qty=1, size="Full", spice="Mild")]))
        for _ in range(15):
            data["request_id"] = secrets.token_urlsafe(18)
            self.assertEqual(self.client.post(path+"/order", data=data).status_code, 302)
        self.assertEqual(self.client.post(path+"/order", data=data).status_code, 302)
        data["request_id"] = secrets.token_urlsafe(18)
        self.assertEqual(self.client.post(path+"/order", data=data).status_code, 429)

    def test_public_browsing_cannot_submit_or_read_table(self):
        guest = self.client
        path = guest.get("/m/1").location
        page = guest.get(path + "?view=bill")
        self.assertIn('id="dish-search"', page.text)
        self.assertIn('id="check-in"', page.text)
        self.assertNotIn('id="open-basket"', page.text)
        for action in ("order", "call", "pay", "review", "quiz", "redeem"):
            self.assertEqual(guest.post(path+"/"+action, data=dict(csrf=self.csrf(guest))).status_code, 403)
        self.assertEqual(guest.get(path+"/games/standings?seating=seating-0").status_code, 403)
        self.assertEqual(guest.post("/ops/action/table-code/1", data=dict(csrf=self.csrf(guest))).location,
                         "/ops/login")

    def test_code_is_single_use_and_bound_to_table(self):
        staff, guest, other = self.app.test_client(), self.client, self.app.test_client()
        self.login(staff)
        path = guest.get("/m/1").location
        second = guest.get("/m/2").location
        code = issue_code(staff)
        for client, url, allowed in [(guest, second, False), (guest, path, True), (other, path, False)]:
            page = client.get(url)
            self.assertNotIn(code, page.text)
            result = client.post(url + "/check-in", data=dict(**at_table(), code=code, csrf=self.csrf(client)), follow_redirects=True)
            self.assertEqual('id="open-basket"' in result.text, allowed)
        check_in(staff, other, path)
        for phone in [guest, other]:
            self.assertIn('id="open-basket"', phone.get(path).text)
            self.assertNotIn('id="open-basket"', phone.get(second).text)
        staff.post("/ops/action/revoke-devices/1", data=dict(csrf=self.csrf(staff)))
        for phone in [guest, other]:
            self.assertEqual(phone.post(path+"/order", data=dict(csrf=self.csrf(phone))).status_code, 403)

    def test_codes_expire_and_limit_incorrect_entries(self):
        staff, guest = self.app.test_client(), self.client
        self.login(staff)
        path = guest.get("/m/1").location
        guest.get(path)
        def enter(value):
            return guest.post(path+"/check-in", data=dict(**at_table(), code=value, csrf=self.csrf(guest)), follow_redirects=True)
        with patch("app.time", return_value=100000):
            code = issue_code(staff)
            wrong = "00000000" if code != "00000000" else "11111111"
            for _ in range(8):
                guest.post(path+"/check-in", data=dict(**at_table(), code=wrong, csrf=self.csrf(guest)))
            self.assertIn('id="check-in"', enter(code).text)
            code = issue_code(staff)
        with patch("app.time", return_value=100301):
            self.assertIn('id="check-in"', enter(code).text)
            check_in(staff, guest, path)
            self.assertIn('id="open-basket"', guest.get(path).text)
        with patch("app.time", return_value=107502):
            self.assertEqual(guest.post(path+"/order", data=dict(csrf=self.csrf(guest))).status_code, 403)

    def test_close_revokes_pending_code_and_previous_guest(self):
        staff, guest = self.app.test_client(), self.client
        self.login(staff)
        path = guest.get("/m/1").location
        check_in(staff, guest, path)
        code = issue_code(staff)
        staff.post("/ops/action/close/1", data=dict(csrf=self.csrf(staff)))
        issue_code(staff)
        guest.post(path+"/check-in", data=dict(**at_table(), csrf=self.csrf(guest), code=code))
        self.assertIn('id="check-in"', guest.get(path).text)
        self.assertEqual(guest.post(path+"/order", data=dict(csrf=self.csrf(guest))).status_code, 403)

    def test_only_one_simultaneous_claim_succeeds(self):
        from concurrent.futures import ThreadPoolExecutor
        staff = self.app.test_client()
        self.login(staff)
        path = self.client.get("/m/1").location
        code = issue_code(staff)
        phones = [self.app.test_client(), self.app.test_client()]
        for phone in phones:
            phone.get(path)

        def claim(phone):
            phone.post(path + "/check-in", data=dict(**at_table(), code=code, csrf=self.csrf(phone)))
            return 'id="open-basket"' in phone.get(path).text

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(claim, phones)), 1)
