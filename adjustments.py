"""Owner-reviewed cancellations and manual returns. Keep original lines and payments intact."""
import secrets
from datetime import datetime
from time import time

from flask import abort, flash, g, redirect, render_template, request, url_for



SCHEMA = """
CREATE TABLE IF NOT EXISTS adjustments(id INTEGER PRIMARY KEY,
    request_key TEXT NOT NULL UNIQUE,
    order_id INTEGER REFERENCES orders(id), item_id INTEGER REFERENCES items(id),
    payment_id INTEGER REFERENCES payments(id),
    label TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount >= 0),
    reason TEXT NOT NULL, requested_by TEXT NOT NULL, created BIGINT NOT NULL,
    state TEXT NOT NULL DEFAULT 'Pending', decided BIGINT, finished BIGINT,
    note TEXT NOT NULL DEFAULT '', reference TEXT NOT NULL DEFAULT '',
    CHECK((order_id IS NOT NULL AND payment_id IS NULL AND state IN ('Pending','Cancelled','Rejected'))
       OR (payment_id IS NOT NULL AND order_id IS NULL AND item_id IS NULL AND amount>0
           AND state IN ('Pending','Approved','Rejected','Refunded'))),
    CHECK(state!='Refunded' OR (finished IS NOT NULL AND reference!=''))
);
CREATE INDEX IF NOT EXISTS adjustment_orders ON adjustments(order_id,state);
CREATE INDEX IF NOT EXISTS adjustment_payments ON adjustments(payment_id,state);
CREATE INDEX IF NOT EXISTS adjustment_dates ON adjustments(state,finished);
CREATE UNIQUE INDEX IF NOT EXISTS pending_cancellation ON adjustments(order_id) WHERE state='Pending';
CREATE UNIQUE INDEX IF NOT EXISTS outstanding_return ON adjustments(payment_id) WHERE state IN ('Pending','Approved');
"""

ACTIVE = """(SELECT line.* FROM items line WHERE NOT EXISTS (
    SELECT 1 FROM adjustments a WHERE a.order_id=line.order_id AND a.state='Cancelled'
    AND (a.item_id IS NULL OR a.item_id=line.id)))"""
FLAGS = """(SELECT MAX(a.id) FROM adjustments a WHERE a.order_id=o.id AND a.state='Pending') AS pending,
           (SELECT MAX(a.id) FROM adjustments a WHERE a.order_id=o.id AND a.state='Cancelled') AS cancelled"""
RETURNED = """(SELECT COALESCE(SUM(a.amount),0) FROM adjustments a
    WHERE a.payment_id=p.id AND a.state='Refunded') AS refunded"""


def install(app, one, read, write):
    def number(value):
        if not value or not value.isascii() or not value.isdigit() or len(value)>10 or not 0 < int(value) <= 2147483647:
            abort(400)
        return int(value)

    def back(message):
        flash(message)
        return redirect(url_for("adjustment_desk"))

    def lines(order):
        return read(f"SELECT * FROM {ACTIVE} i WHERE order_id=? ORDER BY id", (order,))

    def ticket(order):
        return one(f"""SELECT o.*,v.table_id,{FLAGS} FROM orders o JOIN visits v ON v.id=o.visit_id
            WHERE o.id=? AND v.closed IS NULL AND o.status IN ('New','Cooking','Ready')
            AND NOT EXISTS (SELECT 1 FROM payments p WHERE p.visit_id=v.id)""", (order,))

    def paid(payment):
        return one(f"""SELECT p.*,v.table_id,{RETURNED},
            (SELECT MAX(id) FROM adjustments a WHERE a.payment_id=p.id AND state IN ('Pending','Approved')) AS pending
            FROM payments p JOIN visits v ON v.id=p.visit_id
            WHERE p.id=? AND p.confirmed IS NOT NULL AND (?=1 OR v.closed IS NULL)""",
                   (payment, int(g.role != "waiter")))

    @app.template_filter("adjustment_date")
    def date(stamp):
        from business_report import INDIA
        return datetime.fromtimestamp(stamp, INDIA).strftime("%d %b %Y, %H:%M")

    @app.get("/ops/adjustments")
    def adjustment_desk():
        page = min(100000, max(1, request.args.get("page", 1, type=int)))
        order = payment = None
        if "order" in request.args:
            order = ticket(number(request.args["order"]))
            if not order or order["pending"]:
                return back("This order is unavailable or already under review.")
        elif "payment" in request.args:
            payment = paid(number(request.args["payment"]))
            if not payment or payment["pending"] or payment["amount"] <= payment["refunded"]:
                return back("This share is unavailable, fully refunded or already under review.")
        rows = read("""SELECT a.*,v.table_id,sa.email FROM adjustments a
            LEFT JOIN orders o ON o.id=a.order_id LEFT JOIN payments p ON p.id=a.payment_id
            JOIN visits v ON v.id=COALESCE(o.visit_id,p.visit_id)
            LEFT JOIN staff_accounts sa ON sa.uid=a.requested_by
            WHERE ?=1 OR v.closed IS NULL
            ORDER BY CASE WHEN a.state IN ('Pending','Approved') THEN 0 ELSE 1 END,a.id DESC
            LIMIT 21 OFFSET ?""", (int(g.role != "waiter"), (page-1)*20))
        return render_template("ops.html", tab="adjustments", rows=rows[:20], more=len(rows)>20,
                               page=page, order=order, lines=lines(order["id"]) if order else [],
                               payment=payment, key=secrets.token_hex(16))

    @app.post("/ops/adjustments/request")
    def request_adjustment():
        form = request.form
        reason = form.get("reason", "").strip()
        key = form.get("key", "")
        if not 3 <= len(reason) <= 180 or len(key)!=32 or ("order" in form)==("payment" in form):
            return back("Enter a reason of 3–180 characters and choose one order or payment.")
        with write() as conn:
            if one("SELECT id FROM adjustments WHERE request_key=?", (key,)):
                return back("This request was already submitted.")
            order = item = payment = None
            if "order" in form:
                order = number(form["order"])
                row = ticket(order)
                if not row or row["pending"] or form.get("revision","") != str(row["cancelled"] or ""):
                    return back("Order unavailable or already awaiting an owner decision.")
                item = number(form["item"]) if form.get("item") else None
                selected = [i for i in lines(order) if not item or i["id"]==item]
                if not selected:
                    return back("That dish is no longer on this order.")
                label = ", ".join(f"{i['qty']} × {i['dish']} ({i['size']}, {i['spice']})" for i in selected)
                amount = sum(i["qty"]*i["unit"] for i in selected)
            else:
                payment = number(form["payment"])
                row = paid(payment)
                amount = number(form.get("amount"))
                if not row or row["pending"] or amount > row["amount"]-row["refunded"]:
                    return back("Check the remaining payment balance and outstanding requests.")
                label = f"{row['method']} · Share {row['part']} · Paid ₹{row['amount']}"
            conn.execute("""INSERT INTO adjustments
                (request_key,order_id,item_id,payment_id,label,amount,reason,requested_by,created)
                VALUES(?,?,?,?,?,?,?,?,?)""", (key,order,item,payment,label,amount,reason,g.account["uid"],int(time())))
        return back("Request sent for owner approval.")

    @app.post("/ops/adjustments/decision")
    def decide_adjustment():
        if g.role != "owner":
            abort(403)
        form = request.form
        ident = number(form.get("id"))
        action = form.get("action")
        note = form.get("note","").strip()
        ref = form.get("reference","").strip()
        with write() as conn:
            row = one("SELECT * FROM adjustments WHERE id=?", (ident,))
            if not row:
                abort(404)
            state = row["state"]
            stamp = int(time())
            if (action, state) in (("reject", "Pending"), ("void", "Approved")):
                if not 3 <= len(note) <= 180:
                    return back("Give a reason for rejection (3–180 characters).")
                conn.execute("""UPDATE adjustments SET state='Rejected',decided=COALESCE(decided,?),
                    finished=?,note=? WHERE id=?""", (stamp,stamp,note,ident))
                return back("Request rejected. No amounts changed.")
            if action == "approve" and state == "Pending":
                if row["payment_id"]:
                    conn.execute("UPDATE adjustments SET state='Approved',decided=? WHERE id=?", (stamp,ident))
                    return back("Approved. Return the money separately, then record the reference.")
                order = row["order_id"]
                current = ticket(order)
                if not current or current["pending"] != ident:
                    return back("Order changed. No cancellation made.")
                conn.execute("UPDATE adjustments SET state='Cancelled',decided=?,finished=? WHERE id=?",
                             (stamp,stamp,ident))
                remaining = lines(order)
                if not remaining:
                    conn.execute("UPDATE orders SET status='Cancelled' WHERE id=?", (order,))
                    reward = one("SELECT * FROM order_members WHERE order_id=?", (order,))
                    if reward and reward["redeemed"]:
                        conn.execute("UPDATE members SET balance=balance+? WHERE id=?",
                                     (reward["redeemed"],reward["member_id"]))
                elif current["status"] == "Cooking":
                    conn.execute(f"""UPDATE tickets SET status='Ready',changed=? WHERE order_id=?
                        AND station NOT IN (SELECT station FROM {ACTIVE} i WHERE order_id=?)""", (stamp,order,order))
                    if not one("SELECT 1 FROM tickets WHERE order_id=? AND status!='Ready'", (order,)):
                        conn.execute("UPDATE orders SET status='Ready' WHERE id=?", (order,))
                return back("Cancellation approved. The bill has been updated.")
            if action == "complete" and state == "Approved":
                if form.get("returned")!="yes" or not 3 <= len(ref) <= 80:
                    return back("Confirm the money was returned and enter a receipt or transaction reference.")
                if one("""SELECT 1 FROM adjustments WHERE payment_id=? AND state='Refunded'
                          AND lower(reference)=lower(?)""", (row["payment_id"],ref)):
                    return back("That reference was already recorded for this share.")
                payment = paid(row["payment_id"])
                if not payment or row["amount"] > payment["amount"]-payment["refunded"]:
                    return back("Balance changed. Check the original payment.")
                conn.execute("UPDATE adjustments SET state='Refunded',finished=?,reference=? WHERE id=?",
                             (stamp,ref,ident))
                return back("Refund recorded in net sales.")
        return back("Request already processed or changed. Review the current status.")
