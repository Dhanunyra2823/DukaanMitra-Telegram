"""Business logic ("backend tools"). Agents and the AI never touch the database directly:
they can only call these functions, which validate input and write an audit log."""
import json
import math
import re
import time

from . import config
from .db import DAY, audit, log_agent, one, q, run, tx


class ServiceError(Exception):
    pass


def inr(n):
    n = int(round(n))
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return ("-" if n < 0 else "") + "₹" + s


# ---------------- customers ----------------
def customer_by_phone(phone):
    return one("SELECT * FROM customers WHERE phone=?", phone)


def get_or_create_customer(phone, name):
    c = customer_by_phone(phone)
    if c:
        return c
    name = (name or "Customer").strip()[:40] or "Customer"
    run("INSERT INTO customers(name,phone,created) VALUES(?,?,?)", name, phone, time.time())
    audit("system", "New customer", f"{name} ({phone[-4:]})")
    return customer_by_phone(phone)


def find_customers(name):
    name = name.strip().lower()
    rows = q("SELECT * FROM customers WHERE lower(name)=?", name)
    return rows or q("SELECT * FROM customers WHERE lower(name) LIKE ?", name + "%")


def norm_mobile(m):
    """Last 10 digits of an Indian mobile number (handles +91, spaces, dashes)."""
    d = "".join(ch for ch in (m or "") if ch.isdigit())
    return d[-10:] if len(d) >= 10 else ""


def add_customer(name, mobile):
    """Owner saves a customer by name + mobile. They are linked to Telegram when they share their number with the bot."""
    mobile = norm_mobile(mobile)
    if not mobile or not name.strip():
        raise ServiceError("Use: add customer <Name> <10-digit mobile>")
    if one("SELECT 1 FROM customers WHERE mobile=?", mobile):
        raise ServiceError("That mobile number is already saved.")
    run("INSERT INTO customers(name,mobile,created) VALUES(?,?,?)", name.strip().title()[:40], mobile, time.time())
    audit("owner", "Customer added", name)
    return one("SELECT * FROM customers WHERE mobile=?", mobile)


def link_mobile(chat_id, name, mobile):
    """A customer shared their own number (Telegram verifies it is theirs). Link to the shop's saved account if one exists."""
    m = norm_mobile(mobile)
    cur = customer_by_phone(chat_id) or get_or_create_customer(chat_id, name)
    if not m:
        return cur
    saved = one("SELECT * FROM customers WHERE mobile=? AND phone IS NULL", m)
    if saved and saved["id"] != cur["id"]:
        busy = one("SELECT 1 FROM orders WHERE customer_id=? UNION SELECT 1 FROM txns WHERE customer_id=?", cur["id"], cur["id"])
        if not busy:  # brand-new empty account: drop it and use the owner's saved one (keeps old udhaar)
            run("DELETE FROM customers WHERE id=?", cur["id"])
            run("UPDATE customers SET phone=? WHERE id=?", chat_id, saved["id"])
            audit("system", "Customer linked", f"{saved['name']} ({m[-4:]})")
            return one("SELECT * FROM customers WHERE id=?", saved["id"])
    if not one("SELECT 1 FROM customers WHERE mobile=? AND id<>?", m, cur["id"]):
        run("UPDATE customers SET mobile=? WHERE id=?", m, cur["id"])
    return one("SELECT * FROM customers WHERE id=?", cur["id"])


# ---------------- ledger ----------------
def balance(cid):
    r = one("SELECT COALESCE(SUM(CASE WHEN type='payment' THEN -amount ELSE amount END),0) b FROM txns WHERE customer_id=?", cid)
    return r["b"]


def oldest_unpaid(cid):
    paid = one("SELECT COALESCE(SUM(amount),0) s FROM txns WHERE customer_id=? AND type='payment'", cid)["s"]
    for t in q("SELECT * FROM txns WHERE customer_id=? AND type!='payment' ORDER BY created", cid):
        if paid >= t["amount"]:
            paid -= t["amount"]
            continue
        return t["created"]
    return None


def is_overdue(cid):
    s = oldest_unpaid(cid)
    return balance(cid) > 0 and s and time.time() - s > config.OVERDUE_DAYS * DAY


def add_txn(cid, typ, amount, note, key, by="owner", order_id=None):
    """Only path that changes money. Unique key prevents duplicates (e.g. Telegram retries)."""
    if by != "owner":
        raise ServiceError("Only the shop owner can change the ledger.")
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        raise ServiceError("Invalid amount")
    if typ not in ("credit", "payment", "adjust"):
        raise ServiceError("Invalid type")
    if typ != "adjust" and not (0 < amount <= 100000):
        raise ServiceError("Amount must be between ₹1 and ₹1,00,000")
    if not one("SELECT 1 FROM customers WHERE id=?", cid):
        raise ServiceError("Unknown customer")
    with tx() as c:
        if c.execute("SELECT 1 FROM txns WHERE key=?", (key,)).fetchone():
            raise ServiceError("Duplicate prevented: this entry was already saved.")
        if typ == "payment" and amount > balance(cid) + 0.001:
            raise ServiceError(f"Payment is more than the balance ({inr(balance(cid))}).")
        c.execute("INSERT INTO txns(customer_id,type,amount,note,by_user,key,order_id,created) VALUES(?,?,?,?,?,?,?,?)",
                  (cid, typ, amount, (note or "")[:120], by, key, order_id, time.time()))
    name = one("SELECT name FROM customers WHERE id=?", cid)["name"]
    audit(by, f"Ledger {typ}", f"{name} {inr(amount)} key={key}")
    if typ == "payment" and balance(cid) <= 0:
        run("UPDATE reminders SET status='Stopped (paid)' WHERE customer_id=? AND status='Awaiting approval'", cid)
    return balance(cid)


# ---------------- products ----------------
def products():
    return q("SELECT * FROM products ORDER BY name")


def product(pid):
    return one("SELECT * FROM products WHERE id=?", pid)


def find_product(text):
    s = text.lower()
    best = None
    for p in products():
        for a in (p["aliases"] or "").split(",") + [p["name"].lower()]:
            a = a.strip().lower()
            hit = (a in s) if not a.isascii() else re.search(r"\b" + re.escape(a), s)
            if a and hit and (best is None or len(a) > best[1]):
                best = (p, len(a))
    return best[0] if best else None


def low_stock():
    return q("SELECT * FROM products WHERE qty<=min_qty ORDER BY qty")


def add_stock(pid, delta, reason="Manual stock update"):
    with tx() as c:
        p = c.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
        if not p:
            raise ServiceError("Unknown product")
        if p["qty"] + delta < 0:
            raise ServiceError("Stock cannot go below 0")
        c.execute("UPDATE products SET qty=qty+?, updated=? WHERE id=?", (delta, time.time(), pid))
        c.execute("INSERT INTO stock_history(product_id,delta,reason,created) VALUES(?,?,?,?)", (pid, delta, reason, time.time()))
    audit("owner", "Stock change", f"{p['name']} {delta:+d}")
    return product(pid)


def set_price(pid, price):
    if not (0 < price <= 100000):
        raise ServiceError("Invalid price")
    run("UPDATE products SET price=?, updated=? WHERE id=?", price, time.time(), pid)
    audit("owner", "Price change", f"product {pid} -> {price}")


def sales_rate(pid, days=14):
    r = one("SELECT COALESCE(SUM(i.qty),0) s, COUNT(DISTINCT date(o.created,'unixepoch')) d FROM order_items i "
            "JOIN orders o ON o.id=i.order_id WHERE i.product_id=? AND o.status='Completed' AND o.created>=?",
            pid, time.time() - days * DAY)
    return r["s"] / days, r["d"]


# ---------------- orders ----------------
FLOW = {"Pending": ["Confirmed", "Completed", "Cancelled"], "Confirmed": ["Completed", "Cancelled"],
        "Completed": [], "Cancelled": []}


def create_order(cid, items, pay="Cash", source="Telegram"):
    if not items:
        raise ServiceError("No products in order")
    rows = []
    for pid, qty in items:
        p = product(pid)
        if not p:
            raise ServiceError("Unknown product")
        if not (isinstance(qty, int) and 0 < qty <= 200):
            raise ServiceError("Invalid quantity")
        if qty > p["qty"]:
            raise ServiceError(f"only {p['qty']} × {p['name']} in stock")
        rows.append((p, qty))
    total = sum(p["price"] * n for p, n in rows)
    with tx() as c:
        cur = c.execute("INSERT INTO orders(customer_id,total,pay,status,source,deducted,created) VALUES(?,?,?,?,?,0,?)",
                        (cid, total, pay, "Pending", source, time.time()))
        oid = cur.lastrowid
        c.executemany("INSERT INTO order_items VALUES(?,?,?,?,?)", [(oid, p["id"], p["name"], n, p["price"]) for p, n in rows])
    audit("customer" if source == "Telegram" else "owner", "Order created", f"#{oid} {inr(total)}")
    return order(oid)


def order(oid):
    return one("SELECT * FROM orders WHERE id=?", oid)


def order_items(oid):
    return q("SELECT * FROM order_items WHERE order_id=?", oid)


def order_text(oid):
    return ", ".join(f"{i['qty']}× {i['name']}" for i in order_items(oid))


def set_status(oid, status):
    o = order(oid)
    if not o:
        raise ServiceError("Order not found")
    if status not in FLOW[o["status"]]:
        raise ServiceError(f"Order #{oid} is {o['status']}; cannot change to {status}")
    with tx() as c:
        if status == "Completed" and not o["deducted"]:
            items = c.execute("SELECT * FROM order_items WHERE order_id=?", (oid,)).fetchall()
            for i in items:  # check everything first, then deduct (all-or-nothing)
                p = c.execute("SELECT qty,name FROM products WHERE id=?", (i["product_id"],)).fetchone()
                if not p or p["qty"] < i["qty"]:
                    raise ServiceError(f"Not enough stock for {i['name']}")
            for i in items:
                c.execute("UPDATE products SET qty=qty-?, updated=? WHERE id=?", (i["qty"], time.time(), i["product_id"]))
                c.execute("INSERT INTO stock_history(product_id,delta,reason,created) VALUES(?,?,?,?)",
                          (i["product_id"], -i["qty"], f"Order #{oid}", time.time()))
            c.execute("UPDATE orders SET deducted=1 WHERE id=?", (oid,))
        c.execute("UPDATE orders SET status=? WHERE id=?", (status, oid))
    audit("owner", "Order status", f"#{oid} -> {status}")
    return order(oid)


def pending_orders():
    return q("SELECT o.*, c.name cname FROM orders o JOIN customers c ON c.id=o.customer_id "
             "WHERE o.status IN ('Pending','Confirmed') ORDER BY o.created DESC LIMIT 10")


# ---------------- credit approvals ----------------
def request_credit(cid, oid, amount):
    if one("SELECT 1 FROM approvals WHERE order_id=? AND status='Pending'", oid):
        raise ServiceError("Credit already requested for this order")
    run("UPDATE orders SET pay='Udhaar (awaiting approval)' WHERE id=?", oid)
    cur = run("INSERT INTO approvals(customer_id,order_id,amount,status,created) VALUES(?,?,?,?,?)",
              cid, oid, amount, "Pending", time.time())
    return cur.lastrowid


def decide_credit(aid, ok):
    a = one("SELECT * FROM approvals WHERE id=?", aid)
    if not a or a["status"] != "Pending":
        raise ServiceError("This request was already handled.")
    before = balance(a["customer_id"])
    if ok:
        add_txn(a["customer_id"], "credit", a["amount"], f"Order #{a['order_id']} (Telegram)", f"approval-{aid}",
                order_id=a["order_id"])
        run("UPDATE orders SET pay='Udhaar' WHERE id=?", a["order_id"])
    else:
        run("UPDATE orders SET pay='Cash' WHERE id=?", a["order_id"])
    run("UPDATE approvals SET status=? WHERE id=?", "Approved" if ok else "Rejected", aid)
    return a, before, balance(a["customer_id"])


# ---------------- inventory + supplier agents ----------------
def suggest_qty(p):
    rate, _ = sales_rate(p["id"])
    return max(p["min_qty"] * 2, math.ceil(rate * 14) + p["min_qty"]) - p["qty"]


def draft_purchase_orders():
    created = []
    for p in low_stock():
        if one("SELECT 1 FROM purchase_orders WHERE product_id=? AND status='Awaiting approval'", p["id"]):
            continue
        qty = suggest_qty(p)
        cost = round(p["price"] * 0.85)
        rate, _ = sales_rate(p["id"])
        reason = f"{p['qty']} left (min {p['min_qty']}), sells ~{rate:.1f}/day"
        cur = run("INSERT INTO purchase_orders(supplier_id,product_id,qty,cost,total,status,reason,created) VALUES(?,?,?,?,?,?,?,?)",
                  p["supplier_id"], p["id"], qty, cost, qty * cost, "Awaiting approval", reason, time.time())
        created.append(one("SELECT * FROM purchase_orders WHERE id=?", cur.lastrowid))
    if created:
        log_agent("Inventory + Supplier agents", "stock scan", "scanStock, draftPurchaseOrder",
                  f"{len(created)} PO draft(s)", "Success", "Pending",
                  [f"PO #{p['id']}: {p['qty']} units, {inr(p['total'])}" for p in created])
    return created


def decide_po(po_id, ok):
    po = one("SELECT * FROM purchase_orders WHERE id=?", po_id)
    if not po or po["status"] != "Awaiting approval":
        raise ServiceError("This purchase order was already handled.")
    run("UPDATE purchase_orders SET status=? WHERE id=?", "Sent" if ok else "Rejected", po_id)
    audit("owner", "PO " + ("approved" if ok else "rejected"), f"#{po_id}")
    return po


# ---------------- reminders ----------------
def reminder_text(name, amount):
    return (f"Namaskaram {name} garu 🙏 {config.SHOP_NAME} lo mee {inr(amount)} pending balance gurinchi friendly reminder. "
            f"Mee convenience prakaram payment cheyyandi. Reply STOP to stop reminders.")


def draft_reminder(cid):
    c = one("SELECT * FROM customers WHERE id=?", cid)
    b = balance(cid)
    if b <= 0:
        raise ServiceError(f"{c['name']} has no pending balance.")
    if c["optout"]:
        raise ServiceError(f"{c['name']} replied STOP; reminders are off.")
    last = one("SELECT MAX(sent) s FROM reminders WHERE customer_id=? AND sent IS NOT NULL", cid)["s"]
    if last and time.time() - last < 3 * DAY:
        raise ServiceError(f"{c['name']} was reminded less than 3 days ago.")
    if one("SELECT 1 FROM reminders WHERE customer_id=? AND status='Awaiting approval'", cid):
        raise ServiceError(f"A reminder for {c['name']} is already waiting for approval.")
    cur = run("INSERT INTO reminders(customer_id,amount,message,status,created) VALUES(?,?,?,?,?)",
              cid, b, reminder_text(c["name"], b), "Awaiting approval", time.time())
    return one("SELECT * FROM reminders WHERE id=?", cur.lastrowid)


def overdue_customers():
    return [c for c in q("SELECT * FROM customers") if is_overdue(c["id"])]


# ---------------- reports ----------------
def report(days=1):
    lt = time.localtime()
    since = time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1)) if days == 1 else time.time() - days * DAY
    o = one("SELECT COUNT(*) n, COALESCE(SUM(total),0) s FROM orders WHERE status='Completed' AND created>=?", since)
    paid = one("SELECT COALESCE(SUM(amount),0) s FROM txns WHERE type='payment' AND created>=?", since)["s"]
    out = sum(max(0, balance(c["id"])) for c in q("SELECT id FROM customers"))
    top = q("SELECT i.name, SUM(i.qty) n FROM order_items i JOIN orders o ON o.id=i.order_id WHERE o.status='Completed' "
            "AND o.created>=? GROUP BY i.product_id ORDER BY n DESC LIMIT 3", time.time() - 7 * DAY)
    low = low_stock()
    od = overdue_customers()
    lines = [f"📊 *{config.SHOP_NAME}*: {'today' if days == 1 else f'last {days} days'}",
             f"Orders: {o['n']} · Sales: {inr(o['s'])}",
             f"Payments collected: {inr(paid)}",
             f"Udhaar outstanding: {inr(out)}",
             f"Top sellers (7 days): {', '.join(t['name'] for t in top) or '-'}",
             f"Low stock: {', '.join(p['name'] for p in low) or 'none'}",
             f"Overdue udhaar: {', '.join(c['name'] for c in od) or 'none'}"]
    log_agent("Business Reporting Agent", "report", "querySales, queryLedger, queryStock", "Summary", "Success")
    return "\n".join(lines)


# ---------------- conversation state ----------------
def get_state(phone):
    r = one("SELECT state FROM convo WHERE phone=?", phone)
    return json.loads(r["state"]) if r and r["state"] else {}


def save_state(phone, state, inbound=False):
    r = one("SELECT last_inbound FROM convo WHERE phone=?", phone)
    li = time.time() if inbound else (r["last_inbound"] if r else None)
    run("INSERT INTO convo(phone,state,last_inbound) VALUES(?,?,?) ON CONFLICT(phone) DO UPDATE SET state=excluded.state, last_inbound=excluded.last_inbound",
        phone, json.dumps(state), li)


def within_24h(phone):
    r = one("SELECT last_inbound FROM convo WHERE phone=?", phone)
    return bool(r and r["last_inbound"] and time.time() - r["last_inbound"] < 23.5 * 3600)


def new_pending(kind, payload):
    cur = run("INSERT INTO pending_actions(kind,payload,created) VALUES(?,?,?)", kind, json.dumps(payload), time.time())
    return cur.lastrowid


def take_pending(pid):
    """Use a confirmation only once (double taps or Telegram retries do nothing)."""
    with tx() as c:
        r = c.execute("SELECT * FROM pending_actions WHERE id=? AND status='open'", (pid,)).fetchone()
        if not r:
            return None
        if time.time() - r["created"] > 3600:
            c.execute("UPDATE pending_actions SET status='expired' WHERE id=?", (pid,))
            return None
        c.execute("UPDATE pending_actions SET status='done' WHERE id=?", (pid,))
    return r["kind"], json.loads(r["payload"])
