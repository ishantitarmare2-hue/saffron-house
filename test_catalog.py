from contextlib import closing
import json
import re
import secrets
import sqlite3
import unittest
from io import BytesIO

from PIL import Image
import test_security
from catalog import allergen_tags


class MenuTests(unittest.TestCase):
    setUp = test_security.SecurityTests.setUp
    csrf = test_security.SecurityTests.csrf
    begin_login = test_security.SecurityTests.begin_login
    login = test_security.SecurityTests.login

    def start(self):
        self.login(self.client)
        self.guest = self.app.test_client()
        self.path = self.guest.get("/m/1").location
        test_security.check_in(self.client, self.guest, self.path)

    def change(self, key, revision, action, **fields):
        return self.client.post("/ops/menu", data=dict(
            csrf=self.csrf(self.client), id=key, revision=revision, action=action, **fields),
            follow_redirects=True)

    def save(self, key=0, revision=0, **fields):
        data = dict(name="New dal", description="Fresh dal", section="Dal", price="175",
                    spice="Medium", diet="Veg", station="Curry", allergens="Milk")
        return self.change(key, revision, "save", **(data | fields))

    def order(self, key, price):
        return self.guest.post(self.path + "/order", data=dict(
            csrf=self.csrf(self.guest), visit="1", guests=1, request_id=secrets.token_urlsafe(),
            guest_name="Guest", mobile="9000000001", cart=json.dumps([
                dict(id=key, qty=1, size="Regular", spice="Mild", unit=price)])))

    def test_allergen_labels(self):
        for text, expected in [
            ("Milk (ghee), lentils", {"milk", "legumes", "lentils"}),
            ("WHEAT, Cashews & almonds", {"wheat", "nuts"}),
            ("Crustaceans (prawns), milk", {"shellfish", "milk"}),
            ("Nuts", {"nuts", "peanut", "legumes"}), ("Tree nuts", {"nuts"}),
            ("Coconut", {"coconut"}), ("Peanuts", {"peanut", "legumes"}),
            ("None", set()), ("Ask staff", {"unknown"}), ("", {"unknown"}),
            ("Milk, secret blend", {"milk", "unknown"}),
        ]:
            with self.subTest(text=text):
                self.assertEqual(set(allergen_tags(text).split()), expected)

    def test_filter_metadata(self):
        self.start()
        public = self.app.test_client().get(self.path).text
        self.assertIn('id="menu-refine"', public)
        self.assertEqual(public.count('data-allergens='), public.count('<article class="dish"'))
        self.assertIn('data-allergens="unknown"', public)
        self.assertIn('data-spice="Hot"', public)
        self.assertIn('data-diet="Non-veg"', public)
        self.save(1, allergens="Soy, egg", spice="Hot")
        cards = self.guest.get(self.path + "?menu_since=0&seat=seating-0&access=order").json["cards"]
        self.assertRegex(cards, r'data-key="1"[^>]*data-spice="Hot" data-allergens="egg legumes soy"')
        self.change(1, 1, "sold")
        self.assertRegex(self.guest.get(self.path).text, r'data-key="1"[^>]*data-allergens="egg legumes soy"')

    def test_manage(self):
        self.start()
        image = BytesIO()
        Image.new("RGB", (1500, 900), "red").save(image, "JPEG")
        image.write(b" " * 90000)  # Exercise multipart parsing beyond the normal form limit.
        image.seek(0)
        added = self.save(photo=(image, "dish.jpg"))
        self.assertIn("New dal", added.text)
        page = self.guest.get(self.path).text
        self.assertIn("New dal", page)
        photo = self.guest.get(re.search(r'/menu-photo/[a-f0-9]+\.webp', page)[0])
        self.assertEqual(photo.mimetype, "image/webp")
        self.assertEqual(Image.open(BytesIO(photo.data)).width, 1200)
        self.assertEqual(self.order(10000, 175).status_code, 302)
        self.save(10000, 1, price="200", name="New dal special")
        self.assertEqual(self.order(10000, 175).status_code, 409)
        self.assertEqual(self.order(10000, 200).status_code, 302)
        self.assertIn("another device", self.change(10000, 1, "delete").text)
        self.change(10000, 2, "sold")
        self.assertEqual(self.order(10000, 200).status_code, 409)
        self.assertIn("Sold out", self.guest.get(self.path).text)
        self.change(10000, 3, "delete")
        self.assertNotIn("New dal", self.guest.get(self.path).text)
        self.assertEqual(self.order(10000, 200).status_code, 409)
        self.assertIn("/menu-photo/", self.client.get("/ops/orders").text)
        with closing(sqlite3.connect(self.db)) as conn:
            self.assertEqual(conn.execute("SELECT dish,unit FROM items ORDER BY order_id").fetchall(),
                             [("New dal",175),("New dal special",200)])
        self.change(10000, 4, "restore")
        self.change(10000, 5, "available")
        self.assertEqual(self.order(10000, 200).status_code, 302)

    def test_protection(self):
        self.assertEqual(self.client.get("/ops/menu").location, "/ops/login")
        self.start()
        self.assertEqual(self.client.post("/ops/menu", data={"action":"delete"}).status_code,400)
        self.assertIn("Choose a still", self.save(photo=(BytesIO(b"<svg/>"),"x.png")).text)
        self.assertIn("whole rupee", self.save(1, price="-1").text)
        self.assertNotIn("New dal", self.guest.get(self.path).text)
        self.change(5, 0, "sold")
        self.assertNotIn("Mango Lassi Deal", self.guest.get(self.path).text)
        self.assertNotIn('aria-label="Redeem Mango Lassi', self.guest.get(self.path+"?view=extras").text)
        for key in (8, 24, 9):
            self.change(key, 0, "delete")
        self.assertIn("No rewards are available", self.guest.get(self.path+"?view=extras").text)

    def test_menu_sync(self):
        self.start()
        url = self.path + "?seat=seating-0&access=order&menu_since="
        self.assertEqual(self.guest.get(url + "0").status_code, 204)
        self.assertEqual(self.app.test_client().get(url + "0").status_code, 409)
        self.assertEqual(self.guest.get(url.replace("seating-0", "seating-1") + "0").status_code, 409)
        self.change(5, 0, "sold")
        self.client.get(url + "0")
        self.assertEqual(self.client.get("/ops/menu").status_code, 200)
        changed = self.guest.get(url + "0")
        self.assertEqual(changed.headers["Cache-Control"], "no-store")
        self.assertEqual(changed.json["version"], "1")
        self.assertFalse(changed.json["deal"])
        self.assertIn("Sold out", changed.json["cards"])
        self.assertNotIn("csrf", changed.json["cards"])
        self.assertIn("data-plus", changed.json["cards"])
        self.assertEqual(self.guest.get(url + "1").status_code, 204)
        public = self.app.test_client().get(url.replace("access=order", "access=browse") + "0")
        self.assertNotIn("data-plus", public.json["cards"])
        self.change(5, 1, "available")
        self.assertTrue(self.guest.get(url + "1").json["deal"])
        self.assertEqual(self.guest.get(url + "2").status_code, 204)

    def test_checkout_conflict_and_retry(self):
        self.start()
        image = BytesIO()
        Image.new("RGB", (480, 360), "blue").save(image, "JPEG")
        image.seek(0)
        self.save(photo=(image, "dish.jpg"))
        line = dict(id=10000, qty=2, size="Regular", spice="Hot", unit=175, revision=1)
        fields = dict(csrf=self.csrf(self.guest), visit="1", guests=1, request_id=secrets.token_urlsafe())
        def submit():
            return self.guest.post(self.path + "/order", data=dict(fields, cart=json.dumps([line])),
                                   headers={"Accept": "application/json"})
        self.save(10000, 1, allergens="Nuts")
        self.assertEqual(submit().status_code, 409)
        line["revision"] = 2
        result = submit()
        self.assertIn("view=orders", result.json["next"])
        self.assertEqual(result.json, submit().json)
        with closing(sqlite3.connect(self.db)) as conn:
            self.assertEqual(conn.execute("SELECT qty,unit FROM items").fetchall(), [(2, 175)])
