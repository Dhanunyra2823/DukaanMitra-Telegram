"""Telegram bot runner. Uses long polling: no website, no ngrok, no HTTPS needed.
   python bot.py"""
import logging
import time

from apscheduler.schedulers.background import BackgroundScheduler

from . import config
from . import services as S
from .agents import handle, reminder_for
from .db import conn, one
from .db import run as db_run
from .telegram import answer_callback, api, clear_buttons, msg, send, set_commands

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("main")

COMMANDS = {"/start": "hi", "/menu": "menu", "/help": "help", "/stop": "stop"}
ONE_TAP = ("o:", "os:", "ap:", "po:", "rm:", "c:confirm", "c:cancel", "c:credit")  # buttons that vanish after use


def daily_report():
    send(msg(config.OWNER_CHAT_ID, S.report(1)))


def overdue_check():
    """Payment Recovery Agent: drafts reminders, owner must approve each one."""
    for c in S.overdue_customers():
        for m in reminder_for(c, quiet=True):
            send(m)


def _seen(key):
    """Telegram can resend an update after a restart: never handle the same one twice."""
    if one("SELECT 1 FROM processed WHERE msg_id=?", key):
        return True
    db_run("INSERT OR IGNORE INTO processed(msg_id,created) VALUES(?,?)", key, time.time())
    return False


def _name(u):
    return " ".join(x for x in [u.get("first_name"), u.get("last_name")] if x) or u.get("username") or "Customer"


def _run(chat_id, name, text, button=None):
    S.save_state(chat_id, S.get_state(chat_id), inbound=True)
    try:
        outs = handle(chat_id, name, text, button)
    except Exception:
        log.exception("Failed to handle message")
        outs = [msg(chat_id, "Sorry, something went wrong. Please try again. 🙏")]
    for o in outs:
        send(o)


def _ask_number(chat_id):
    """After a new customer's first message, politely ask (once) for their mobile number."""
    if chat_id == config.OWNER_CHAT_ID:
        return
    c = S.customer_by_phone(chat_id)
    st = S.get_state(chat_id)
    if c and not c["mobile"] and not st.get("asked_mobile"):
        st["asked_mobile"] = True
        S.save_state(chat_id, st)
        send(msg(chat_id, "📱 Optional: tap the button below to share your mobile number, so the shop can find your account. 🙏",
                 ask_contact=True))


def on_message(m):
    chat = m.get("chat", {})
    if chat.get("type") != "private":
        return  # ignore groups and channels
    chat_id, u = str(chat["id"]), m.get("from", {})
    name = _name(u)
    if m.get("contact"):
        ct = m["contact"]
        if str(ct.get("user_id")) != str(u.get("id")):
            send(msg(chat_id, "Please share your own number using the button. 🙏"))
            return
        c = S.link_mobile(chat_id, name, ct.get("phone_number", ""))
        send(msg(chat_id, f"✅ Thank you {c['name']}! Your number is saved.", remove_keyboard=True))
        return
    text = (m.get("text") or "").strip()
    if not text:
        send(msg(chat_id, "Please type a message or tap a button 🙏"))
        return
    if text.startswith("/"):
        cmd = text.split()[0].split("@")[0].lower()
        if cmd == "/myid":
            send(msg(chat_id, f"Your chat ID is: *{chat_id}*\nThe owner puts this in the .env file as OWNER_CHAT_ID."))
            return
        text = COMMANDS.get(cmd, text)
        if cmd == "/start" and chat_id != config.OWNER_CHAT_ID:
            _run(chat_id, name, text)
            _ask_number(chat_id)
            return
    _run(chat_id, name, text)


def on_callback(cq):
    msg_obj = cq.get("message") or {}
    chat = msg_obj.get("chat", {})
    if chat.get("type") != "private":
        return
    chat_id, data = str(chat["id"]), cq.get("data", "")
    answer_callback(cq.get("id"))
    title = ""
    for row in (msg_obj.get("reply_markup") or {}).get("inline_keyboard", []):
        for b in row:
            if b.get("callback_data") == data:
                title = b.get("text", "")
    if data.startswith(ONE_TAP) and msg_obj.get("message_id"):
        clear_buttons(chat_id, msg_obj["message_id"])
    _run(chat_id, _name(cq.get("from", {})), title, data)


def process_update(u):
    key = f"tg{u.get('update_id')}"
    if _seen(key):
        return
    if "callback_query" in u:
        on_callback(u["callback_query"])
    elif "message" in u:
        on_message(u["message"])


def run_bot():
    conn()
    if not config.BOT_TOKEN:
        raise SystemExit("TELEGRAM_BOT_TOKEN is missing in .env (get it from @BotFather).")
    me = api("getMe")
    if not me:
        raise SystemExit("Telegram did not accept the token. Check TELEGRAM_BOT_TOKEN in .env.")
    api("deleteWebhook")           # polling and webhooks cannot be used together
    set_commands()
    sched = BackgroundScheduler(timezone=config.TIMEZONE)
    sched.add_job(daily_report, "cron", hour=21, minute=0)
    sched.add_job(overdue_check, "cron", hour=10, minute=30)
    sched.start()
    log.info("DukaanMitra is live as @%s  | owner id: %s  | DRY_RUN=%s  | Gemini=%s", me.get("username"),
             config.OWNER_CHAT_ID or "NOT SET (send /myid to the bot)", config.DRY_RUN, bool(config.GEMINI_API_KEY))
    offset = None
    while True:
        try:
            params = {"timeout": 30, "allowed_updates": ["message", "callback_query"]}
            if offset:
                params["offset"] = offset
            updates = api("getUpdates", _timeout=45, **params)
            if updates is None:
                time.sleep(3)      # network problem or another copy of the bot is running
                continue
            for u in updates:
                offset = u["update_id"] + 1
                try:
                    process_update(u)
                except Exception:
                    log.exception("Update failed")
        except KeyboardInterrupt:
            log.info("Stopped.")
            break


if __name__ == "__main__":
    run_bot()
