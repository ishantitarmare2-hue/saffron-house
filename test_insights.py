from contextlib import closing
from datetime import datetime
from io import BytesIO
from zipfile import ZipFile
import sqlite3
import unittest

from xml.etree import ElementTree
from business_report import INDIA
import test_security


class InsightTests(unittest.TestCase):
    setUp = test_security.SecurityTests.setUp
    csrf = test_security.SecurityTests.csrf
    begin_login = test_security.SecurityTests.begin_login
    login = test_security.SecurityTests.login

    def seed(self, start):
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("INSERT INTO visits(id,table_id,opened,split) VALUES(1,1,?,3)", (start,))
            db.execute("INSERT INTO visits(id,table_id,opened,closed,split) VALUES(2,2,?,?,2)", (start-10,start+86401))
            db.executemany("""INSERT INTO payments(visit_id,part,amount,method,confirmed,discount)
                            VALUES(?,?,?,?,?,?)""",
                           [(1,1,270,'Card',start,30),(1,2,300,'Cash',start+86399,0),
                            (1,3,300,'UPI',None,0),(2,1,100,'Cash',start-1,0),(2,2,100,'UPI',start+86400,0)])
            db.execute("INSERT INTO reviews VALUES(1,5,'private comment',?)", (start,))
            db.execute("INSERT INTO members(id) VALUES('person')")
            db.execute("INSERT INTO guest_records(visit_id,member_id,created,reviewed,stars) VALUES(1,'person',?,?,4)",
                       (start,start))
            for i, state in enumerate(('Served','Declined','New','Served'),1):
                db.execute("INSERT INTO orders(id,visit_id,guests,status,created,request_id) VALUES(?,?,1,?,?,?)",
                           (i, 2 if i==3 else 1, state, start, str(i)))
                db.execute("""INSERT INTO items(order_id,dish,size,spice,notes,qty,unit,station)
                            VALUES(?,?,'Regular','Mild','',3,?,'Curry')""",
                           (i, ['Masala Dal','Declined dish','Unserved dish','Free reward'][i-1],0 if i==4 else 300))
            db.commit()

    def test_dashboard(self):
        c = self.client
        path = "/ops/analytics"
        self.assertEqual(c.get(path).location, "/ops/login")
        self.login(c)
        self.assertIn("No confirmed payments", c.get(path).text)
        self.assertEqual(c.get(path+"?period=bogus").status_code,400)
        self.assertEqual(c.get(path+"?period=custom&start=2026-05-02&end=2026-05-01").status_code,400)
        start = int(datetime(2026,5,1,tzinfo=INDIA).timestamp())
        self.seed(start)
        report = c.get(path+"?period=custom&start=2026-05-01&end=2026-05-01").text
        for text in ("₹570","2 confirmed payments","₹30</strong>","4.5","2 reviews","Masala Dal","₹900",
                     "₹270 · 47%","₹300 · 53%","Closed unserved","00:00","23:00","2 served"):
            self.assertIn(text, report)
        for text in ("UPI","Declined dish","Unserved dish","Free reward","private comment"):
            self.assertNotIn(text,report)
        self.assertIn("₹770",c.get(path+"?period=all").text)
        for period in ("week","month","today"):
            self.assertEqual(c.get(path+"?period="+period).status_code,200)

    def test_completed_split_and_export(self):
        self.login(self.client)
        start = int(datetime(2026,5,1,tzinfo=INDIA).timestamp())
        self.seed(start)
        url = "/ops/analytics/export.xlsx"
        filters = dict(period="custom", start="2026-05-01", end="2026-05-01")
        self.assertEqual(self.client.post(url, data=filters).status_code, 400)
        filters["csrf"] = self.csrf(self.client)
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("UPDATE payments SET confirmed=? WHERE visit_id=1 AND part=3", (start+60,))
            db.execute("UPDATE items SET dish='=1+2' WHERE order_id=1")
            db.commit()
        page = self.client.get("/ops/analytics?period=custom&start=2026-05-01&end=2026-05-01")
        self.assertIn("₹870.00", page.text)
        self.assertIn("1 fully paid bill", page.text)
        response = self.client.post(url, data=filters)
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.cache_control.no_store)
        self.assertIn("2026-05-01_to_2026-05-01", response.headers["Content-Disposition"])
        with ZipFile(BytesIO(response.data)) as book:
            self.assertIn("xl/charts/chart1.xml", book.namelist())
            def cells(index):
                sheet = ElementTree.fromstring(book.read(f"xl/worksheets/sheet{index}.xml"))
                self.assertFalse(sheet.findall(".//{*}f"))
                return {c.attrib["r"]: c.findtext("{*}v") for c in sheet.findall(".//{*}c")}
            summary = cells(1)
            self.assertEqual([float(summary["B"+str(i)]) for i in range(5,14)],
                             [870,3,30,4,2,1,870,4.5,2])
            trend = cells(2)
            self.assertEqual(sum(int(trend[f"B{i}"]) for i in range(5,29)),870)
            self.assertEqual(cells(4)["B5"], "3")
            strings = book.read("xl/sharedStrings.xml")
            self.assertIn(b"=1+2", strings)
            self.assertNotIn(b"private comment", strings)

    def test_split_across_days_and_empty_range(self):
        self.login(self.client)
        start = int(datetime(2026, 5, 1, tzinfo=INDIA).timestamp())
        self.seed(start)
        def day(date):
            return self.client.get(f"/ops/analytics?period=custom&start={date}&end={date}").text
        self.assertIn("0 fully paid bills", day("2026-05-01"))
        completed = day("2026-05-02")
        self.assertIn("1 fully paid bill", completed)
        self.assertIn("₹200.00", completed)
        self.assertIn("₹100</strong>", completed)
        self.assertIn("No confirmed payments", day("2026-05-03"))
        filters = dict(period="custom", start="2026-05-03", end="2026-05-03", csrf=self.csrf(self.client))
        response = self.client.post("/ops/analytics/export.xlsx", data=filters)
        with ZipFile(BytesIO(response.data)) as book:
            self.assertNotIn("xl/charts/chart1.xml", book.namelist())
            self.assertIn("xl/worksheets/sheet5.xml", book.namelist())
        filters["end"] = "2026-05-02"
        self.assertEqual(self.client.post("/ops/analytics/export.xlsx", data=filters).status_code,400)
