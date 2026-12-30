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
        self.assertEqual(len(rows),4)  # request burst, account, network, overall workload
        for key, in rows:
            self.assertRegex(key, r"^[a-f0-9]{64}$")

    def owner_and_team(self):
        import os
        import secrets
        self.staff_pass = secrets.token_urlsafe(24)
        self.login(self.client)
        self.assertIn("Staff accounts",self.client.get("/ops/accounts").text)
        for role in ("manager","waiter","chef"):
            self.create_staff(role)
        env = patch.dict(os.environ, STAFF_MAIL_FROM="Restaurant <staff@example.org>")
        env.start()
        self.addCleanup(env.stop)

    def create_staff(self, role):
        return self.client.post("/ops/accounts", data=dict(csrf=self.csrf(self.client),
            email=role+"@example.org",password=self.password,action="create",
            role=role,new_password=self.staff_pass))

    def staff_login(self, role, trusted=True, pending=False):
        c = self.app.test_client()
        c.get("/ops/login")
        email = role+"@example.org"
        result = c.post("/ops/login",data=dict(csrf=self.csrf(c),email=email,password=self.staff_pass))
        self.assertEqual(result.location,"/ops/verify")
        self.send.assert_called_with(email,self.inbox.code)
        if not pending:
            result = c.post("/ops/verify",data=dict(csrf=self.csrf(c),code=self.inbox.code,
                            trust="day" if trusted else ""))
            self.assertEqual(result.location,"/ops/kitchen" if role=="chef" else "/ops/floor")
        return c

    def test_accounts_access_matrix(self):
        self.owner_and_team()
        for role, pages in {
            "manager":{"floor","orders","kitchen","payments","menu","rewards","tables","password"},
            "waiter":{"floor","orders","payments","password"},
            "chef":{"kitchen","password"}
        }.items():
            c = self.staff_login(role)
            for page in ("floor","orders","kitchen","payments","accounts","menu","customers","password","rewards","tables","analytics"):
                response = c.get("/ops/"+page)
                self.assertEqual(response.status_code,200 if page in pages else 403,(role,page))
                if page in pages:
                    self.assertNotIn('href="/ops/accounts"',response.text)
                    self.assertNotIn('href="/ops/customers"',response.text)
            for path in ("accounts","customers/export.xlsx","analytics/export.xlsx","tables/wifi","sign-out-others"):
                self.assertEqual(c.post("/ops/"+path,data=dict(csrf=self.csrf(c))).status_code,403)
            if role != "manager":
                for path in ("menu","action/reward-approve/1","action/reward-reject/1"):
                    self.assertEqual(c.post("/ops/"+path,data=dict(csrf=self.csrf(c))).status_code,403)
                self.assertEqual(c.get("/ops/tables/1.svg").status_code,403)
                self.assertEqual(c.get("/ops/tables/1.png").status_code,403)
            if role=="chef":
                self.assertEqual(c.get("/ops").location,"/ops/kitchen")
                for action in ("confirm","send","serve","close","table-code","revoke-devices","assign","arrive"):
                    self.assertEqual(c.post("/ops/action/"+action+"/1",data=dict(csrf=self.csrf(c))).status_code,403)
            if role=="waiter":
                self.assertNotIn("Sales today",c.get("/ops/floor").text)
                self.assertEqual(c.post("/ops/action/ticket/1",data=dict(csrf=self.csrf(c))).status_code,403)
                test_security.issue_code(c)

    def test_disable_revokes_every_login_path(self):
        self.owner_and_team()
        trusted = self.staff_login("chef")
        temporary = self.staff_login("chef",False)
        pending = self.staff_login("chef",pending=True)
        with closing(sqlite3.connect(self.db)) as db:
            uid, revision = db.execute("SELECT uid,revision FROM staff_accounts WHERE role='chef'").fetchone()
        result=self.client.post("/ops/accounts",data=dict(csrf=self.csrf(self.client),
            action="disable",uid=uid,revision=revision,password=self.password))
        self.assertEqual(result.status_code,302)
        for c in (trusted,temporary):
            self.assertEqual(c.get("/ops/kitchen").location,"/ops/login")
        self.assertEqual(test_security.verify(pending,self.inbox.code).location,"/ops/login")
        self.assertEqual(self.client.get("/ops/accounts").status_code,200)

    def test_sender_required_and_owner_unchanged(self):
        import os
        self.owner_and_team()
        with patch.dict(os.environ,STAFF_MAIL_FROM="onboarding@resend.dev"):
            self.assertIn("Staff email setup pending",self.client.get("/ops/accounts").text)
            phone=self.app.test_client()
            phone.get("/ops/login")
            self.send.reset_mock()
            result=phone.post("/ops/login",data=dict(csrf=self.csrf(phone),email="chef@example.org",
                                                     password=self.staff_pass))
            self.assertEqual(result.status_code,503)
            self.send.assert_not_called()
            self.assertEqual(self.login(phone).location,"/ops/floor")

    def test_staff_password_change_is_scoped(self):
        import secrets
        self.owner_and_team()
        chef = self.staff_login("chef")
        other = self.staff_login("chef")
        password = secrets.token_urlsafe(24)
        result = chef.post("/ops/password",data=dict(csrf=self.csrf(chef),current_password=self.staff_pass,
                           new_password=password,confirm_password=password))
        self.assertEqual(result.location,"/ops/kitchen")
        self.assertEqual(chef.get("/ops/kitchen").status_code,200)
        self.assertEqual(chef.get("/ops/accounts").status_code,403)
        self.assertEqual(other.get("/ops/kitchen").location,"/ops/login")
        self.assertEqual(self.client.get("/ops/accounts").status_code,200)

    def test_unauthenticated_endpoints(self):
        import re
        c = self.client
        c.get("/ops/login")
        for rule in self.app.url_map.iter_rules():
            if not rule.rule.startswith("/ops") or rule.endpoint in ("login","verify_login","forgot_password","reset_staff_password"):
                continue
            path=re.sub(r"<int:\w+>","1",rule.rule).replace("<action>","send")
            for method in rule.methods & {"GET","POST"}:
                r=c.get(path) if method=="GET" else c.post(path,data=dict(csrf=self.csrf(c)))
                self.assertEqual(r.location,"/ops/login",(path,method))

    def test_network_limit_across_accounts(self):
        c=self.client
        c.get("/ops/login")
        with patch("app.check_password_hash",return_value=False),patch("app.time",return_value=100001):
            for i in range(13):
                r=c.post("/ops/login",data=dict(csrf=self.csrf(c),email=f"u{i}@example.org",password="bad"),
                         headers={"X-Forwarded-For":f"192.0.2.{i}"})
                self.assertEqual(r.status_code,429 if i==12 else 200)

    def test_manager_downgrade_rejects_old_sessions_and_stale_edits(self):
        self.owner_and_team()
        manager = self.staff_login("manager")
        self.assertEqual(manager.get("/ops/menu").status_code,200)
        with closing(sqlite3.connect(self.db)) as db:
            uid, revision = db.execute("SELECT uid,revision FROM staff_accounts WHERE role='manager'").fetchone()
        fields = dict(csrf=self.csrf(self.client),action="update",uid=uid,revision=revision,role="chef")
        url = "/ops/accounts"
        self.client.post(url,data=dict(**fields,password="wrong"))
        self.assertEqual(manager.get("/ops/menu").status_code,200)
        self.client.post(url,data=dict(**fields,password=self.password))
        self.assertEqual(manager.get("/ops/menu").location,"/ops/login")
        fields["role"] = "manager"
        self.client.post(url,data=dict(**fields,password=self.password))
        with closing(sqlite3.connect(self.db)) as db:
            self.assertEqual(db.execute("SELECT role FROM staff_accounts WHERE uid=?",(uid,)).fetchone()[0],"chef")
        fields["role"] = "owner"
        self.assertEqual(self.client.post(url,data=dict(**fields,password=self.password)).status_code,400)

    def test_old_owner_sessions_require_fresh_verification(self):
        import hashlib
        from time import time
        import secrets
        now=int(time())
        old=secrets.token_urlsafe()
        def digest(value):
            return hashlib.sha256(value.encode()).hexdigest()
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("INSERT INTO staff_sessions VALUES(?,?,?)",(digest(old),now+600,now))
            db.execute("INSERT INTO staff_browsers VALUES(?,?,?)",
                       (digest(old),digest("staff-access-v2:owner@example.org"),now+600))
            db.commit()
        with self.client.session_transaction() as session:
            session.update(staff_token=old,email_verified=digest("owner@example.org"))
        self.client.set_cookie("staff_access",old,path="/ops")
        self.assertEqual(self.client.get("/ops/accounts").location,"/ops/login")
        self.assertEqual(self.login(self.client).location,"/ops/floor")

    def test_waiter_history_and_rewards_are_restricted(self):
        self.owner_and_team()
        waiter = self.staff_login("waiter")
        with closing(sqlite3.connect(self.db)) as db:
            db.execute("INSERT INTO visits(id,table_id,opened,closed,split) VALUES(1,1,1,2,1)")
            db.execute("INSERT INTO payments(visit_id,part,amount,method,confirmed,payer) VALUES(1,1,10,'Cash',1,'Historical')")
            db.execute("INSERT INTO visits(id,table_id,opened) VALUES(2,2,3)")
            db.execute("INSERT INTO orders(visit_id,guests,created,request_id) VALUES(2,1,4,'reward')")
            db.execute("INSERT INTO members(id) VALUES('tester')")
            db.execute("INSERT INTO order_members(order_id,member_id,redeemed) VALUES(1,'tester',100)")
            db.commit()
        self.assertNotIn("Historical",waiter.get("/ops/payments").text)
        self.assertEqual(waiter.get("/ops/payments/1/receipt").status_code,404)
        for action in ("send","decline"):
            self.assertEqual(waiter.post("/ops/action/"+action+"/1",data=dict(csrf=self.csrf(waiter))).status_code,403)
