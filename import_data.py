"""Load the shop's REAL products, customers and suppliers from the CSV files in data/.
   python import_data.py            -> add / update from CSV
   python import_data.py --fresh    -> delete ALL demo data first, then import (use once before going live)"""
import csv
import os
import sys
import time

from app import config
from app.db import conn, one, run
from app.services import norm_mobile

FRESH = "--fresh" in sys.argv


def phone91(p):
    d = "".join(ch for ch in (p or "") if ch.isdigit())
    return "91" + d if len(d) == 10 else d


def rows(name):
    path = os.path.join("data", name)
    if not os.path.exists(path):
        print(f"  (skip: {path} not found)")
        return []
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


c = conn()
if FRESH:
    ans = input("This deletes ALL existing data (orders, udhaar, chats). Type YES to continue: ")
    if ans.strip() != "YES":
        sys.exit("Cancelled.")
    for t in ["order_items", "orders", "txns", "approvals", "purchase_orders", "reminders", "pending_actions",
              "convo", "stock_history", "agent_log", "products", "customers", "suppliers"]:
        c.execute(f"DELETE FROM {t}")
    print("All old data removed.")

now = time.time()
n = 0
for r in rows("suppliers.csv"):
    name = r["name"].strip()
    if not name:
        continue
    if one("SELECT 1 FROM suppliers WHERE name=?", name):
        run("UPDATE suppliers SET phone=? WHERE name=?", phone91(r.get("phone")), name)
    else:
        run("INSERT INTO suppliers(name,phone) VALUES(?,?)", name, phone91(r.get("phone")))
    n += 1
print(f"Suppliers: {n}")

n = 0
for r in rows("products.csv"):
    name = r["name"].strip()
    if not name:
        continue
    try:
        price, stock, mn = float(r["price"]), int(r["stock"]), int(r["min_stock"])
    except (ValueError, KeyError):
        print(f"  ! skipped '{name}': price/stock/min_stock must be numbers")
        continue
    s = one("SELECT id FROM suppliers WHERE name=?", (r.get("supplier") or "").strip())
    aliases = ",".join(a.strip().lower() for a in (r.get("aliases") or "").replace(";", ",").split(",") if a.strip())
    aliases = aliases or name.lower().split()[0]
    pack = float(r["pack_kg"]) if (r.get("pack_kg") or "").strip() else None
    vals = (r.get("telugu_name", ""), aliases, r.get("category", ""), price, r.get("unit", ""), pack, stock, mn,
            s["id"] if s else None, now)
    if one("SELECT 1 FROM products WHERE name=?", name):
        run("UPDATE products SET te=?,aliases=?,cat=?,price=?,unit=?,pack=?,qty=?,min_qty=?,supplier_id=?,updated=? WHERE name=?", *vals, name)
    else:
        run("INSERT INTO products(te,aliases,cat,price,unit,pack,qty,min_qty,supplier_id,updated,name) VALUES(?,?,?,?,?,?,?,?,?,?,?)", *vals, name)
    n += 1
print(f"Products: {n}")

n = 0
for r in rows("customers.csv"):
    name, mob = r["name"].strip(), norm_mobile(r.get("phone") or r.get("mobile"))
    if not name or not mob:
        print(f"  ! skipped '{name}': need a 10-digit mobile number")
        continue
    if one("SELECT 1 FROM customers WHERE mobile=?", mob):
        run("UPDATE customers SET name=? WHERE mobile=?", name, mob)
    else:
        run("INSERT INTO customers(name,mobile,created) VALUES(?,?,?)", name, mob, now)
    n += 1
print(f"Customers: {n}")
print(f"\nDone. Database: {config.DB_PATH}")
print("Tip: set SEED_DEMO=false in .env so demo data is never added again.")
print("Customers join Telegram when they open the bot and tap 'Share my number'.")
