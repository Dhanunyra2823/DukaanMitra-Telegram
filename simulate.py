"""Try DukaanMitra on your laptop WITHOUT Telegram.
   python simulate.py
Switch who is typing:  /owner   /customer Suresh   /new 555123
Tap a button:          #<button id>   (ids are shown in [brackets])"""
import os
import sys

os.environ["DRY_RUN"] = "true"
os.environ["SEED_DEMO"] = "true"
os.environ["OWNER_CHAT_ID"] = "1000001"   # fake owner for the simulator
os.environ["DB_PATH"] = "simulator.db"
from app import config, services as S          # noqa: E402
from app.agents import handle                  # noqa: E402
from app.db import conn, one                   # noqa: E402

conn()


def show(m):
    who = "OWNER" if m["to"] == config.OWNER_CHAT_ID else (one("SELECT name FROM customers WHERE phone=?", m["to"]) or {"name": m["to"]})["name"]
    print(f"\n  ┌─ to {who} " + "─" * 30)
    for line in m["text"].split("\n"):
        print("  │ " + line)
    for i, t in m["buttons"]:
        print(f"  │  ( {t} )  [{i}]")
    for t, link in m.get("urls", []):
        print(f"  │  [ {t} ] {link[:70]}")
    for i, t, d in m["rows"]:
        print(f"  │  • {t}: {d}  [{i}]")
    print("  └" + "─" * 40)


me, name = "7000001", "Suresh"
print(__doc__)
from app.db import run                         # noqa: E402
run("UPDATE customers SET phone=? WHERE id=1 AND phone IS NULL", me)   # demo Suresh = simulated Telegram user
print("You are customer Suresh (simulated).")
while True:
    try:
        line = input(f"\n{name} > ").strip()
    except (EOFError, KeyboardInterrupt):
        print()
        break
    if not line:
        continue
    if line == "/owner":
        me, name = config.OWNER_CHAT_ID, "OWNER"
        continue
    if line.startswith("/customer "):
        rows = S.find_customers(line.split(" ", 1)[1])
        if rows:
            if not rows[0]["phone"]:   # demo customers have no Telegram yet: give them a fake simulator id
                from app.db import run
                run("UPDATE customers SET phone=? WHERE id=?", f"700{rows[0]['id']:04d}", rows[0]["id"])
            me, name = f"700{rows[0]['id']:04d}", rows[0]["name"]
        else:
            print("not found")
        continue
    if line.startswith("/new "):
        me, name = line.split(" ", 1)[1], "New customer"
        continue
    if line in ("/quit", "/exit"):
        break
    S.save_state(me, S.get_state(me), inbound=True)
    btn = line[1:] if line.startswith("#") else None
    for m in handle(me, name, "" if btn else line, btn):
        show(m)
