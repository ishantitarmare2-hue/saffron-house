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

from app import create_app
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
    return client.post("/ops/verify", data=dict(csrf=csrf, code=code, trust="day"))


def issue_code(staff, table=1):
    with staff.session_transaction() as session:
        csrf = session["csrf"]
    page = staff.post(f"/ops/action/table-code/{table}", data={"csrf": csrf}, follow_redirects=True)
    return re.search(fr'data-table-code="{table}">([0-9]{{8}})<', page.text)[1]


def check_in(staff, guest, path, table=1):
    guest.get(path)
    with guest.session_transaction() as session:
        csrf = session["csrf"]
    return guest.post(path + "/check-in", data=dict(csrf=csrf, code=issue_code(staff, table)))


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

    def test_code_only_ordering(self):
        staff = self.client
        self.login(staff)
        floor = staff.get("/ops/floor").text
        self.assertNotIn("Demo mode", floor)
        self.assertNotIn("Restaurant location", floor)
        self.assertEqual(staff.get("/ops/location").status_code, 404)
        self.assertEqual(staff.post("/ops/demo", data=dict(csrf=self.csrf(staff))).status_code, 404)
        self.assertEqual(staff.get("/demo/old/ops/floor").status_code, 404)
        guest = self.app.test_client()
        path = guest.get("/m/1").location
        page = guest.get(path)
        self.assertIn("Unlock ordering", page.text)
        self.assertNotIn("location.js", page.text)
        self.assertIn("geolocation=()", page.headers["Permissions-Policy"])
        check_in(staff, guest, path)
        self.assertIn('id="open-basket"', guest.get(path).text)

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
        self.assertEqual(c.post("/ops/demo", data=dict(csrf=self.csrf(c))).status_code, 404)
        previous = c.get_cookie("session").value
        self.assertEqual(verify(c, code).location, "/ops/floor")
        self.assertEqual(c.get("/ops/floor").status_code, 200)
        c.set_cookie("session", previous)
        self.assertEqual(verify(c, code).location, "/ops/login")

    def test_private_browser_reopens_until_fixed_deadline(self):
        c = self.client
        with patch("app.time", return_value=100000) as clock:
            self.login(c)
            cookie = c.get_cookie("staff_access", path="/ops")
            self.assertTrue(cookie.http_only)
            self.assertEqual(cookie.max_age, 86400)
            self.assertEqual(cookie.same_site, "Lax")
            self.assertIn("24h 00m 00s", c.get("/ops/floor").text)
            self.assertNotIn('type="password"', c.get("/").text)
            self.assertEqual(c.get("/ops/login").location, "/ops/floor")
            c.get("/customers")
            c.delete_cookie("session")
            clock.return_value += 3661
            self.assertIn("22h 58m 59s", c.get("/ops/orders").text)
            clock.return_value = 186399
            self.assertIn("00h 00m 01s", c.get("/ops/floor").text)
            self.assertEqual(c.get_cookie("staff_access", path="/ops").value, cookie.value)
            self.assertEqual(self.send.call_count, 1)
            clock.return_value += 1
            self.assertEqual(c.get("/ops/orders").location, "/ops/login")
            self.assertIn("Send email code", c.get("/ops/login").text)
            self.assertEqual(self.begin_login(c).location, "/ops/verify")
            self.assertEqual(self.send.call_count, 2)

    def test_old_otp_only_token_cannot_open_workspace(self):
        c = self.client
        token = secrets.token_urlsafe(32)
        from hashlib import sha256
        with closing(sqlite3.connect(self.db)) as conn, conn:
            conn.execute("INSERT INTO staff_browsers VALUES(?,?,?)",
                         (sha256(token.encode()).hexdigest(), sha256(b"owner@example.org").hexdigest(), int(time())+3600))
        for name in ("staff_browser", "staff_access"):
            c.set_cookie(name, token, path="/ops")
        self.assertEqual(c.get("/ops/orders").location, "/ops/login")
        self.assertEqual(self.begin_login(c).location, "/ops/verify")

    def test_dashboard_email_timer_in_live_views(self):
        c = self.client
        with patch("app.time", return_value=100000) as clock:
            self.login(c)
            clock.return_value += 125
            for tab in ("floor", "orders", "kitchen", "payments", "rewards", "password", "tables"):
                page = c.get("/ops/" + tab)
                self.assertEqual(page.status_code, 200)
                self.assertIn("23h 57m 55s", page.text)
            c.post("/ops/logout", data=dict(csrf=self.csrf(c)))
            self.assertNotIn("staff-verification", self.app.test_client().get("/m/1", follow_redirects=True).text)
            self.assertEqual(self.send.call_count, 1)

    def test_shared_and_signed_out_browsers(self):
        c = self.client
        self.login(c)
        cookie = c.get_cookie("staff_access", path="/ops")
        c.post("/ops/logout", data=dict(csrf=self.csrf(c)))
        self.assertIsNone(c.get_cookie("staff_access", path="/ops"))
        c.set_cookie("staff_access", cookie.value, path="/ops")
        self.assertEqual(c.get("/ops/floor").location, "/ops/login")
        self.assertEqual(self.begin_login(c).location, "/ops/verify")
        result = c.post("/ops/verify", data=dict(csrf=self.csrf(c), code=self.inbox.code, shared="yes"))
        self.assertEqual(result.location, "/ops/floor")
        self.assertIsNone(c.get_cookie("staff_access", path="/ops"))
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
                     cart=json.dumps([dict(id=1, qty=1, size="Full", spice="Mild", notes="")]))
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
             cart=json.dumps([dict(id=1, qty=10, size="Full", spice="Mild", notes="")]))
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

    def test_background_refresh_does_not_extend_staff_session(self):
        with patch("app.time", return_value=100000) as clock:
            self.begin_login(self.client)
            self.client.post("/ops/verify", data=dict(csrf=self.csrf(self.client), code=self.inbox.code, shared="yes"))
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
        with patch("app.time", return_value=186400):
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
        data = dict(csrf=self.csrf(self.client), visit="seating-0", guests=1,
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
            result = client.post(url + "/check-in", data=dict(code=code, csrf=self.csrf(client)), follow_redirects=True)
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
            return guest.post(path+"/check-in", data=dict(code=value, csrf=self.csrf(guest)), follow_redirects=True)
        with patch("app.time", return_value=100000):
            code = issue_code(staff)
            wrong = "00000000" if code != "00000000" else "11111111"
            for _ in range(8):
                guest.post(path+"/check-in", data=dict(code=wrong, csrf=self.csrf(guest)))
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
        guest.post(path+"/check-in", data=dict(csrf=self.csrf(guest), code=code))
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
            phone.post(path + "/check-in", data=dict(code=code, csrf=self.csrf(phone)))
            return 'id="open-basket"' in phone.get(path).text

        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sum(pool.map(claim, phones)), 1)
