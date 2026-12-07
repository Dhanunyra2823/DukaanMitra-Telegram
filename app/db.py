"""SQLite database: schema + demo seed data.
All money changes are stored as separate rows in `txns`; balances are always computed."""
import json
import sqlite3
import time
from contextlib import contextmanager

from . import config

DAY = 86400

SCHEMA = """
-- phone = the customer's Telegram chat id (NULL until they open the bot); mobile = their 10-digit mobile number
CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT UNIQUE,
  optout INTEGER DEFAULT 0, created REAL, mobile TEXT);
CREATE TABLE IF NOT EXISTS suppliers(id INTEGER PRIMARY KEY, name TEXT, phone TEXT);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, name TEXT NOT NULL, te TEXT, aliases TEXT,
  cat TEXT, price REAL NOT NULL CHECK(price>=0), unit TEXT, pack REAL, qty INTEGER NOT NULL CHECK(qty>=0),
  min_qty INTEGER NOT NULL, supplier_id INTEGER REFERENCES suppliers(id), updated REAL);
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id),
  total REAL, pay TEXT, status TEXT, source TEXT, deducted INTEGER DEFAULT 0, created REAL);
CREATE TABLE IF NOT EXISTS order_items(order_id INTEGER REFERENCES orders(id), product_id INTEGER,
  name TEXT, qty INTEGER, price REAL);
CREATE TABLE IF NOT EXISTS txns(id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id),
  type TEXT CHECK(type IN ('credit','payment','adjust')), amount REAL, note TEXT, by_user TEXT,
  key TEXT UNIQUE NOT NULL, order_id INTEGER, created REAL);
CREATE TABLE IF NOT EXISTS approvals(id INTEGER PRIMARY KEY, customer_id INTEGER, order_id INTEGER,
  amount REAL, status TEXT, created REAL);
CREATE TABLE IF NOT EXISTS purchase_orders(id INTEGER PRIMARY KEY, supplier_id INTEGER, product_id INTEGER,
  qty INTEGER, cost REAL, total REAL, status TEXT, reason TEXT, created REAL);
CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY, customer_id INTEGER, amount REAL,
  message TEXT, status TEXT, created REAL, sent REAL);
CREATE TABLE IF NOT EXISTS pending_actions(id INTEGER PRIMARY KEY, kind TEXT, payload TEXT,
  status TEXT DEFAULT 'open', created REAL);
CREATE TABLE IF NOT EXISTS convo(phone TEXT PRIMARY KEY, state TEXT, last_inbound REAL);
CREATE TABLE IF NOT EXISTS stock_history(id INTEGER PRIMARY KEY, product_id INTEGER, delta INTEGER,
  reason TEXT, created REAL);
CREATE TABLE IF NOT EXISTS agent_log(id INTEGER PRIMARY KEY, agent TEXT, request TEXT, tool TEXT,
  action TEXT, status TEXT, approval TEXT, trace TEXT, created REAL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, user TEXT, action TEXT, detail TEXT, created REAL);
CREATE TABLE IF NOT EXISTS processed(msg_id TEXT PRIMARY KEY, created REAL);
"""

_conn = None


def conn():
    global _conn
    if _conn is None:
        import os
        os.makedirs(os.path.dirname(config.DB_PATH) or ".", exist_ok=True)
        _conn = sqlite3.connect(config.DB_PATH, check_same_thread=False, isolation_level=None)
        _conn.row_factory = sqlite3.Row
        _conn.execute("PRAGMA foreign_keys=ON")
        _conn.executescript(SCHEMA)
        if "mobile" not in [r["name"] for r in _conn.execute("PRAGMA table_info(customers)")]:
            _conn.execute("ALTER TABLE customers ADD COLUMN mobile TEXT")
        _conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_customers_mobile ON customers(mobile) WHERE mobile IS NOT NULL")
        if config.SEED_DEMO and not _conn.execute("SELECT 1 FROM products LIMIT 1").fetchone():
            seed()
    return _conn


@contextmanager
def tx():
    """Atomic transaction: everything inside commits together or not at all."""
    c = conn()
    c.execute("BEGIN IMMEDIATE")
    try:
        yield c
        c.execute("COMMIT")
    except Exception:
        c.execute("ROLLBACK")
        raise


def q(sql, *a):
    return conn().execute(sql, a).fetchall()


def one(sql, *a):
    return conn().execute(sql, a).fetchone()


def run(sql, *a):
    return conn().execute(sql, a)


def audit(user, action, detail):
    run("INSERT INTO audit(user,action,detail,created) VALUES(?,?,?,?)", user, action, detail, time.time())


def log_agent(agent, request, tool, action, status, approval="Not required", trace=None):
    run("INSERT INTO agent_log(agent,request,tool,action,status,approval,trace,created) VALUES(?,?,?,?,?,?,?,?)",
        agent, request[:300], tool, action, status, approval, json.dumps(trace or []), time.time())


def seed():
    """Demo data (fake mobile numbers; demo customers are not linked to any Telegram account). Replace with the real shop's data before going live."""
    c = _conn
    now = time.time()
    c.executemany("INSERT INTO suppliers(id,name,phone) VALUES(?,?,?)", [
        (1, "Sri Lakshmi Traders", "919000020001"), (2, "Godavari Oils & Foods", "919000020002"),
        (3, "Krishna Dairy Supplies", "919000020003"), (4, "Coastal FMCG Distributors", "919000020004")])
    P = [("Sona Masoori Rice", "బియ్యం", "rice,biyyam,బియ్యం,biyam", "Grains", 300, "5 kg bag", 5, 7, 5, 1),
         ("Sugar", "చక్కెర", "sugar,chakkera,చక్కెర", "Essentials", 45, "1 kg", 1, 4, 10, 1),
         ("Sunflower Oil", "నూనె", "oil,nune,నూనె", "Oils", 150, "1 litre", None, 18, 8, 2),
         ("Toor Dal", "కందిపప్పు", "dal,pappu,kandi,పప్పు", "Pulses", 140, "1 kg", 1, 3, 6, 1),
         ("Wheat Atta", "గోధుమ పిండి", "atta,wheat,godhuma", "Grains", 260, "5 kg bag", 5, 12, 4, 1),
         ("Milk", "పాలు", "milk,paalu,palu,పాలు", "Dairy", 30, "500 ml", None, 40, 20, 3),
         ("Tea Powder", "టీ పొడి", "tea,chai", "Beverages", 120, "250 g", None, 15, 5, 2),
         ("Salt", "ఉప్పు", "salt,uppu,ఉప్పు", "Essentials", 25, "1 kg", 1, 30, 10, 2),
         ("Eggs (6 pack)", "గుడ్లు", "egg,gudlu,గుడ్లు", "Dairy", 42, "6 pcs", None, 0, 10, 3),
         ("Bath Soap", "సబ్బు", "soap,sabbu,సబ్బు", "Personal care", 38, "1 bar", None, 25, 10, 4),
         ("Biscuits", "బిస్కెట్లు", "biscuit", "Snacks", 20, "1 pack", None, 50, 15, 4),
         ("Turmeric Powder", "పసుపు", "turmeric,pasupu,పసుపు", "Spices", 35, "100 g", None, 9, 5, 2)]
    c.executemany("INSERT INTO products(name,te,aliases,cat,price,unit,pack,qty,min_qty,supplier_id,updated) "
                  "VALUES(?,?,?,?,?,?,?,?,?,?,?)", [p + (now,) for p in P])
    names = ["Suresh", "Lakshmi", "Ravi", "Padma", "Venkat", "Anjali", "Kiran", "Srinivas", "Durga", "Mahesh"]
    c.executemany("INSERT INTO customers(id,name,mobile,created) VALUES(?,?,?,?)",
                  [(i + 1, n, f"987650{i + 1:04d}", now - 120 * DAY) for i, n in enumerate(names)])
    import random
    rnd = random.Random(7)
    oid = 1000
    for d in range(44, 0, -1):
        for _ in range(4 + rnd.randint(0, 3)):
            cid = rnd.choice([1, 2, 4, 5, 6, 7, 8, 9, 10])
            oid += 1
            items, seen = [], set()
            for _k in range(1 + rnd.randint(0, 2)):
                pid = rnd.choice([1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12])
                if pid in seen:
                    continue
                seen.add(pid)
                name, price = P[pid - 1][0], P[pid - 1][4]
                items.append((oid, pid, name, 1 + rnd.randint(0, 2), price))
            ts = now - d * DAY + rnd.randint(0, 40000)
            c.execute("INSERT INTO orders(id,customer_id,total,pay,status,source,deducted,created) VALUES(?,?,?,?,?,?,?,?)",
                      (oid, cid, sum(i[3] * i[4] for i in items), rnd.choice(["Cash", "UPI"]), "Completed", "Counter", 1, ts))
            c.executemany("INSERT INTO order_items VALUES(?,?,?,?,?)", items)
        if d in (42, 35):  # Ravi used to buy weekly, then stopped
            oid += 1
            c.execute("INSERT INTO orders VALUES(?,?,?,?,?,?,?,?)", (oid, 3, 300, "UPI", "Completed", "Counter", 1, now - d * DAY))
            c.execute("INSERT INTO order_items VALUES(?,?,?,?,?)", (oid, 1, P[0][0], 1, 300))
    k = 0
    for cid, typ, amt, d, note in [(1, "credit", 500, 20, "Monthly groceries"), (1, "credit", 300, 10, "Rice + oil"),
                                   (1, "payment", 200, 5, "UPI"), (2, "credit", 1200, 25, "Festival purchase"),
                                   (2, "payment", 400, 12, "Cash"), (5, "credit", 1500, 30, "Bulk rice"),
                                   (4, "credit", 650, 6, "Groceries"), (7, "credit", 900, 18, "Groceries"),
                                   (7, "payment", 250, 3, "Cash")]:
        k += 1
        c.execute("INSERT INTO txns(customer_id,type,amount,note,by_user,key,created) VALUES(?,?,?,?,?,?,?)",
                  (cid, typ, amt, note, "owner", f"seed-{k}", now - d * DAY))
