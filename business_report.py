"""Read-only operations reports. All monetary values are whole rupees."""
from collections import Counter

from adjustments import ACTIVE
from datetime import datetime, timedelta, timezone

INDIA = timezone(timedelta(hours=5, minutes=30))
DAY = 86400
STAGES = ("Received", "Preparing", "Ready", "Served", "Declined", "Cancelled", "Closed unserved")


def report(read, bounds):
    # Use one database statement so a new payment or ticket cannot move
    # between sections while the manager is reading this snapshot.
    start, stop = bounds or (0, 253402300800)
    rows = read(f"""
        WITH selected_orders AS (
            SELECT o.id, CASE WHEN v.closed IS NOT NULL AND o.status NOT IN ('Declined','Served','Cancelled')
                              THEN 'Closed unserved'
                          WHEN o.status='New' THEN 'Received'
                          WHEN o.status='Cooking' THEN 'Preparing'
                          ELSE o.status END AS stage
            FROM orders o JOIN visits v ON v.id=o.visit_id WHERE o.created >= ? AND o.created < ?
        ), best AS (
            SELECT i.dish, SUM(i.qty) AS quantity, SUM(i.qty*i.unit) AS value
            FROM {ACTIVE} i JOIN selected_orders s ON s.id=i.order_id
            WHERE s.stage='Served' AND i.unit>0
            GROUP BY i.dish ORDER BY quantity DESC, value DESC, i.dish LIMIT 5
        ), bills AS (
            SELECT p.visit_id, SUM(p.amount) AS paid
            FROM payments p JOIN visits v ON v.id=p.visit_id
            GROUP BY p.visit_id, v.split
            HAVING COUNT(p.confirmed)=v.split AND MAX(p.confirmed)>=? AND MAX(p.confirmed)<?
        ), scores AS (
            SELECT stars FROM reviews WHERE created >= ? AND created < ?
            UNION ALL
            SELECT stars FROM guest_records WHERE reviewed >= ? AND reviewed < ? AND stars IS NOT NULL
        )
        SELECT 'payment' AS kind, method AS label, (CAST(confirmed AS BIGINT)+19800)/3600 AS bucket,
               COUNT(*) AS n, SUM(amount) AS amount, SUM(discount) AS savings
        FROM payments WHERE confirmed >= ? AND confirmed < ?
        GROUP BY method, (CAST(confirmed AS BIGINT)+19800)/3600
        UNION ALL
        SELECT 'order',stage,0,COUNT(*),0,0 FROM selected_orders GROUP BY stage
        UNION ALL
        SELECT 'dish',dish,0,quantity,value,0 FROM best
        UNION ALL
        SELECT 'bills','',0,COUNT(*),COALESCE(SUM(paid),0),0 FROM bills
        UNION ALL
        SELECT 'rating','',0,COUNT(stars),COALESCE(SUM(stars),0),0 FROM scores
        UNION ALL
        SELECT 'adjustment',state,0,COUNT(*),SUM(amount),0 FROM adjustments
        WHERE state IN ('Refunded','Cancelled') AND finished >= ? AND finished < ? GROUP BY state
    """,
        (start, stop) * 6)

    hours, methods, orders = Counter(), Counter(), Counter()
    dishes = []
    hourly_methods = Counter()
    method_counts = Counter()
    refunds = returned = cancellations = 0
    bills = paid = 0
    payments = discounts = reviews = 0
    rating = None
    for row in rows:
        kind, label = row["kind"], row["label"]
        amount, n = int(row["amount"]), int(row["n"])
        if kind == "payment":
            hours[int(row["bucket"])] += amount
            methods[label] += amount
            method_counts[label] += n
            hourly_methods[int(row["bucket"]), label] += amount
            payments += n
            discounts += int(row["savings"])
        elif kind == "adjustment":
            if label == "Refunded":
                refunds, returned = n, amount
            else:
                cancellations = n
        elif kind == "bills":
            bills, paid = n, amount
        elif kind == "order":
            orders[label] = n
        elif kind == "dish":
            dishes.append(dict(name=label, qty=n, value=amount))
        elif kind == "rating":
            reviews = n
            rating = amount / n if n else None

    collected = sum(methods.values())
    series = []
    if hours:
        # At most 31 bars. Include empty days and use hourly bars for a single day.
        first = (start + 19800) // DAY if bounds else min(hours) // 24
        last = (stop - 1 + 19800) // DAY if bounds else max(hours) // 24
        width = 1 if first == last else 24 * ((last - first + 31) // 31)
        values = Counter()
        for hour, amount in hours.items():
            values[(hour - first * 24) // width] += amount
        breakdown = Counter()
        for (hour, method), amount in hourly_methods.items():
            breakdown[(hour - first * 24) // width, method] += amount
        for i, hour in enumerate(range(first*24, (last+1)*24, width)):
            point = datetime(1970, 1, 1, tzinfo=INDIA) + timedelta(hours=hour)
            if width == 1:
                label = point.strftime("%H:00")
            elif width == 24:
                label = point.strftime("%d %b")
            else:
                final = min(last, (hour+width)//24-1)
                end = datetime(1970, 1, 1, tzinfo=INDIA) + timedelta(days=final)
                label = point.strftime("%d %b %Y") + " – " + end.strftime("%d %b %Y")
            series.append(dict(label=label, amount=values[i],
                               methods={key: breakdown[i, key] for key in methods}))
    return dict(bills=bills, average=paid / bills if bills else None, method_counts=method_counts,
                refunds=refunds, returned=returned, net=collected-returned, cancellations=cancellations,
                collected=collected, payments=payments, discounts=discounts,
                methods=methods.most_common(), reviews=reviews, rating=rating,
                dishes=sorted(dishes, key=lambda d: (-d["qty"], -d["value"], d["name"])),
                orders=[(s, orders[s]) for s in STAGES], served=orders["Served"],
                placed=sum(orders.values()), declined=orders["Declined"],
                series=series, peak=max(series, key=lambda p: p["amount"], default=None))


def workbook(data, dates):
    """Export only aggregates, without payment identities or private comments."""
    from io import BytesIO
    from xlsxwriter import Workbook

    output = BytesIO()
    with Workbook(output, {"in_memory": True, "strings_to_formulas": False,
                           "strings_to_urls": False}) as book:
        title = book.add_format(dict(bg_color="#49232E", font_color="#FFE1A9", bold=True,
                                     font_size=15, valign="vcenter"))
        caption = book.add_format(dict(font_color="#653747", italic=True))
        head = book.add_format(dict(bg_color="#F2E2CC", font_color="#49232E", bold=True))
        formats = {key: book.add_format(dict(num_format=fmt, font_color="#322420", valign="vcenter"))
                   for key, fmt in {"money": '"₹"#,##0', "decimal": '"₹"#,##0.00', "number": "#,##0",
                                    "rating": "0.0", "share": "0.0%", "text": "@"}.items()}

        def table(name, columns, widths, rows):
            sheet = book.add_worksheet(name)
            last = len(columns) - 1
            sheet.hide_gridlines(2)
            sheet.freeze_panes(4, 1)
            sheet.merge_range(0, 0, 0, last, "Saffron House  /  " + name, title)
            sheet.set_row(0, 32)
            sheet.merge_range(1, 0, 1, last, dates.replace("_to_", " to ") + "  ·  IST", caption)
            sheet.write_row(3, 0, columns, head)
            for col, width in enumerate(widths):
                sheet.set_column(col, col, width)
            for index, row in enumerate(rows, 4):
                sheet.set_row(index, 21)
                for col, (value, style) in enumerate(row):
                    sheet.write(index, col, value, formats[style])
            if rows:
                sheet.autofilter(3, 0, 3 + len(rows), last)
            return sheet

        summary = [
            ("Collected", data["collected"], "money", "Confirmed shares including tips, after discounts"),
            ("Confirmed payments", data["payments"], "number", "By confirmation date"),
            ("Card discounts", data["discounts"], "money", "Already deducted from collections"),
            ("Orders received", data["placed"], "number", "Includes declined orders, by placement date"),
            ("Served orders", data["served"], "number", "Of orders placed in the period"),
            ("Paid bills", data["bills"], "number", "All shares confirmed, by final payment date"),
            ("Average bill", data["average"], "decimal", "One bill per fully paid visit"),
            ("Food rating", data["rating"], "rating", "Out of five, by review date"),
            ("Reviews", data["reviews"], "number", "Ratings only"),
            ("Refunds completed", data["refunds"], "number", "By date money was returned"),
            ("Refunded", data["returned"], "money", "Completed returns only"),
            ("Net collections", data["net"], "money", "Confirmed payments less completed refunds"),
            ("Cancellations", data["cancellations"], "number", "Approved requests, including individual lines")]
        table("Summary", ["Metric", "Value", "Basis"], [26, 20, 58],
              [[(name, "text"), (value, style), (basis, "text")] for name, value, style, basis in summary])
        methods = [m for m, amount in data["methods"]]
        trend = table("Collections", ["Time (IST)", "Collected", *methods], [34, 19] + [19]*len(methods),
                      [[(p["label"], "text"), (p["amount"], "money")] +
                       [(p["methods"][m], "money") for m in methods] for p in data["series"]])
        if data["series"]:
            chart = book.add_chart({"type": "column"})
            last = 3 + len(data["series"])
            chart.add_series({"categories": ["Collections", 4, 0, last, 0],
                              "values": ["Collections", 4, 1, last, 1], "fill": {"color": "#70374A"}})
            chart.set_title({"name": "Confirmed collections (₹)"})
            chart.set_legend({"none": True})
            trend.insert_chart(3, len(methods) + 3, chart)
        table("Payment methods", ["Method", "Payments", "Collected", "Share"], [24, 16, 20, 16],
              [[(m, "text"), (data["method_counts"][m], "number"), (a, "money"),
                (a / (data["collected"] or 1), "share")] for m, a in data["methods"]])
        table("Top dishes", ["Served dish", "Quantity", "Before discounts and tips"], [48, 16, 30],
              [[(d["name"], "text"), (d["qty"], "number"), (d["value"], "money")] for d in data["dishes"]])
        table("Order progress", ["Status", "Orders"], [34, 22],
              [[(stage, "text"), (count, "number")] for stage, count in data["orders"]])
    output.seek(0)
    return output
