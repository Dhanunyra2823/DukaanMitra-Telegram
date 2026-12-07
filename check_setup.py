"""Checks your .env and your Telegram connection before you go live.
   python check_setup.py"""
import sys

from app import config
from app.telegram import api

ok = True


def bad(msg):
    global ok
    ok = False
    print("  ❌ " + msg)


print("\n1) Bot token")
if not config.BOT_TOKEN or config.BOT_TOKEN.startswith("paste_"):
    bad("TELEGRAM_BOT_TOKEN is missing in .env (create a bot with @BotFather)")
else:
    me = api("getMe")
    if me:
        print(f"  ✅ Connected to your bot: @{me['username']}   →  https://t.me/{me['username']}")
    else:
        bad("Telegram rejected the token. Copy it again from @BotFather.")

print("\n2) Owner")
if config.OWNER_CHAT_ID:
    print(f"  ✅ OWNER_CHAT_ID = {config.OWNER_CHAT_ID}")
else:
    bad("OWNER_CHAT_ID is empty. Open your bot, press Start, send /myid, then paste the number in .env")
    ups = api("getUpdates") if config.BOT_TOKEN and not config.BOT_TOKEN.startswith("paste_") else None
    seen = {}
    for u in ups or []:
        ch = (u.get("message") or {}).get("chat") or {}
        if ch.get("type") == "private":
            seen[ch["id"]] = ch.get("first_name", "")
    for cid, nm in seen.items():
        print(f"     found chat: {nm} → {cid}   (if this is the owner, use this number)")

print(f"\n3) Other\n  ℹ️  DRY_RUN={config.DRY_RUN}  SEED_DEMO={config.SEED_DEMO}")
if config.DRY_RUN:
    print("  ⚠️  DRY_RUN=true: messages will only be printed, not sent")
print("  ✅ Gemini key set" if config.GEMINI_API_KEY else "  ℹ️  Gemini not set: the built-in rule engine will be used")

print("\nNext: python bot.py   (keep it running), then open your bot in Telegram and press Start.")
print("\nAll good ✅" if ok else "\nFix the ❌ items above, then run this again.")
sys.exit(0 if ok else 1)
