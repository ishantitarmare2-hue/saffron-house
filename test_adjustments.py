import secrets
import sqlite3
import unittest
from contextlib import closing
from io import BytesIO
from unittest.mock import patch
from zipfile import ZipFile

import business_report
import test_access
import test_order_sync

DESK = "/ops/adjustments"


class AdjustmentTests(unittest.TestCase):
    for name in ("setUp", "csrf", "begin_login", "login", "start", "place", "act", "board"):
        locals()[name] = getattr(test_order_sync.OrderSyncTests, name)
    for name in ("owner_and_team","create_staff","staff_login"):
        locals()[name] = getattr(test_access.AccessTests, name)

    def query(self, sql, args=()):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.row_factory = sqlite3.Row
            return db.execute(sql, args).fetchall()

    def submit(self, client=None, **data):
        c = client or self.client
        params = dict(key=secrets.token_hex(16), reason="Wrong dish") | data
        response = c.post(DESK+"/request", data=dict(csrf=self.csrf(c), **params))
        self.assertEqual(response.location, DESK)

    def decide(self, action, ident=1, **data):
        response = self.client.post(DESK+"/decision", data=dict(
            csrf=self.csrf(self.client), id=ident, action=action, **data))
        self.assertEqual(response.location, DESK)

    def test_pause_then_remove_one_station(self):
        self.start()
        self.place()
        self.act("send")
        self.act("ticket", station="Curry", current="Queued")
        self.act("ticket", station="Curry", current="Preparing")
        before, _ = self.board("/ops/kitchen")
        self.assertIn("Entire remaining order", self.client.get(DESK+"?order=1").text)
        self.submit(order=1,item=999)
        self.submit(order=1,reason="   ")
        self.submit(order=1,item=2)
        self.submit(order=1)
        self.assertEqual(len(self.query("SELECT * FROM adjustments")),1)
        pending, page = self.board("/ops/kitchen", before)
        self.assertIn("Pause preparation",page)
        self.act("ticket",station="Drinks",current="Queued")
        self.act("close")
        self.assertIn("Cancellation under review", self.guest.get(self.path+"?view=orders").text)
        self.assertEqual(self.query("SELECT status FROM tickets WHERE station='Drinks'")[0][0],"Queued")
        self.decide("approve")
        self.assertNotIn('data-station="Drinks"',self.board("/ops/kitchen",pending)[1])
        self.assertEqual(self.query("SELECT status FROM orders")[0][0],"Ready")
        self.submit(order=1)  # stale screen
        self.act("serve")
        self.submit(order=1,revision=1)
        self.assertEqual(len(self.query("SELECT * FROM adjustments")),1)
        self.assertEqual(len(self.query("SELECT * FROM items")),2)
        total = self.query("SELECT unit FROM items WHERE id=1")[0][0]
        self.assertEqual(self.query("SELECT awarded FROM order_members")[0][0],total//10)
        self.assertEqual(self.guest.post(self.path+"/pay",data=dict(csrf=self.csrf(self.guest),
            visit=1,split=1,method="Cash")).status_code,302)
        self.assertEqual(self.query("SELECT amount FROM payments")[0][0],total)
        self.act("confirm")
        self.assertEqual(len(business_report.report(self.query,None)["dishes"]),1)
        self.submit(payment=1,amount=10)
        self.decide("approve",2)
        self.decide("complete",2,returned="yes",reference="receipt-1")
        self.assertIn("Net bill",self.guest.get(self.path+"?view=bill").text)
        self.assertIn("Request refund",self.client.get("/ops/payments").text)

    def test_full_cancel_reject_and_repeat(self):
        self.start()
        self.place()
        key = secrets.token_hex(16)
        self.submit(order=1,key=key)
        self.act("send")
        self.assertEqual(self.query("SELECT status FROM orders")[0][0],"New")
        self.decide("reject",note="Customer wants to keep it")
        self.submit(order=1,key=key)
        self.submit(order=1)
        self.decide("approve",2)
        self.decide("reject",2,note="stale screen")
        self.assertIn('data-stage="Cancelled"',self.board(self.path+"?view=orders")[1])
        self.assertIn('data-stage="Cancelled"',self.board("/ops/orders")[1])
        self.act("close")
        report = business_report.report(self.query,None)
        self.assertEqual(report["cancellations"],1)
        self.assertEqual(dict(report["orders"])["Cancelled"],1)
        self.assertEqual(report["net"],0)

    def test_split_refund_completion_date_and_export(self):
        self.start()
        self.query("UPDATE visits SET split=2")
        self.query("""INSERT INTO payments(visit_id,part,amount,discount,method,confirmed)
                   VALUES(1,1,90,10,'Card',100),(1,2,100,0,'Cash',NULL)""")
        self.submit(payment=2,amount=30)
        self.submit(payment=1,amount=91)
        self.submit(payment=1,amount=30)
        self.submit(payment=1,amount=20)
        self.decide("complete",returned="yes",reference="invalid")
        self.decide("approve")
        self.decide("complete",reference="missing checkbox")
        self.assertEqual(business_report.report(self.query,None)["net"],90)
        with patch("adjustments.time",return_value=200000):
            self.decide("complete",returned="yes",reference="cash-23")
        self.decide("complete",returned="yes",reference="duplicate")
        self.submit(payment=1,amount=61)
        self.assertEqual(len(self.query("SELECT * FROM adjustments")),1)
        self.assertEqual(business_report.report(self.query,(0,150000))["net"],90)
        self.assertEqual(business_report.report(self.query,(150000,250000))["net"],-30)
        self.assertIn("Net paid",self.client.get("/ops/payments/1/receipt").text)
        self.assertIn("Net collections · ₹60",self.client.get("/ops/analytics?period=all").text)
        self.assertIn("cash-23",self.client.get(DESK).text)
        data = self.client.post("/ops/analytics/export.xlsx",data=dict(
            csrf=self.csrf(self.client),period="all")).data
        with ZipFile(BytesIO(data)) as book:
            self.assertIn(b"Net collections",book.read("xl/sharedStrings.xml"))
            self.assertNotIn(b"cash-23",book.read("xl/sharedStrings.xml"))
        self.act("close")
        self.submit(payment=1,amount=60)
        self.decide("approve",2)
        self.decide("reject",2,note="Stale screen")
        self.assertEqual(self.query("SELECT state FROM adjustments WHERE id=2")[0][0],"Approved")
        self.decide("void",2,note="No refund due")
        self.submit(payment=1,amount=60)
        self.decide("approve",3)
        self.decide("complete",3,returned="yes",reference="cash-23")
        self.assertEqual(business_report.report(self.query,None)["net"],60)
        self.decide("complete",3,returned="yes",reference="cash-24")
        self.assertEqual(business_report.report(self.query,None)["net"],0)

    def test_owner_only(self):
        self.owner_and_team()
        waiter = self.staff_login("waiter")
        self.query("INSERT INTO visits(table_id,opened,split) VALUES(1,1,1)")
        self.query("INSERT INTO payments(visit_id,part,method,amount,confirmed) VALUES(1,1,'Cash',55,10)")
        self.assertEqual(self.client.post(DESK+"/request").status_code,400)
        self.assertEqual(self.staff_login("chef").get(DESK).status_code,403)
        self.submit(waiter,payment=1,amount=5)
        for c in (waiter,self.staff_login("manager")):
            self.assertIn("Wrong dish",c.get(DESK).text)
            self.assertNotIn("Approve refund",c.get(DESK).text)
            for action in ("approve","reject","complete"):
                self.assertEqual(c.post(DESK+"/decision",data=dict(csrf=self.csrf(c),id=1,action=action)).status_code,403)
        self.act("close")
        self.assertNotIn("Wrong dish",waiter.get(DESK).text)
        self.assertIn("Approve refund",self.client.get(DESK).text)
