"""Sends a test message to the owner, to prove sending works.
   python send_test.py
(The owner must have opened the bot and pressed Start at least once.)"""
from app import config
from app.telegram import api

if not config.BOT_TOKEN or not config.OWNER_CHAT_ID:
    raise SystemExit("Set TELEGRAM_BOT_TOKEN and OWNER_CHAT_ID in .env first.")
r = api("sendMessage", chat_id=int(config.OWNER_CHAT_ID), text="✅ DukaanMitra test message. Sending works!")
print("✅ Sent! Check Telegram." if r else "❌ Failed. Did the owner press Start on the bot? Is OWNER_CHAT_ID right?")
