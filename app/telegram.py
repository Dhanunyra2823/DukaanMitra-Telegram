"""Talks to the Telegram Bot API (free, no business verification).
With DRY_RUN=true (or no token) messages are printed instead of sent."""
import html
import logging
import re

import httpx

from . import config

log = logging.getLogger("telegram")
OUTBOX = []  # used by the simulator and tests


def msg(to, text, buttons=None, rows=None, list_button="Choose", urls=None, ask_contact=False, remove_keyboard=False):
    """buttons: (id, title) tap buttons. rows: (id, title, description) menu items.
    urls: (title, link) buttons that open a link (e.g. WhatsApp). list_button is kept for compatibility."""
    return {"to": str(to or ""), "text": text, "buttons": buttons or [], "rows": rows or [], "list_button": list_button,
            "urls": urls or [], "ask_contact": ask_contact, "remove_keyboard": remove_keyboard}


def _html(t):
    """*bold* and _italic_ (WhatsApp style used in our texts) -> Telegram HTML."""
    t = html.escape(t, quote=False)
    t = re.sub(r"\*([^*\n]+)\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<!\w)_([^_\n]+)_(?!\w)", r"<i>\1</i>", t)
    return t


def _plain(t):
    return t.replace("*", "")


def _markup(m):
    if m.get("ask_contact"):
        return {"keyboard": [[{"text": "📱 Share my number", "request_contact": True}]],
                "resize_keyboard": True, "one_time_keyboard": True}
    if m.get("remove_keyboard"):
        return {"remove_keyboard": True}
    kb = []
    if m["buttons"]:
        btns = [{"text": t[:40], "callback_data": i[:64]} for i, t in m["buttons"]]
        if all(len(b["text"]) <= 14 for b in btns):
            kb.append(btns)          # short buttons side by side
        else:
            kb += [[b] for b in btns]
    elif m["rows"]:
        if all(i.startswith("m:") for i, _t, _d in m["rows"]):   # main menu: two columns
            cells = [{"text": t[:30], "callback_data": i[:64]} for i, t, _d in m["rows"]]
            kb += [cells[k:k + 2] for k in range(0, len(cells), 2)]
        else:
            kb += [[{"text": (f"{t} · {d}" if d else t)[:60], "callback_data": i[:64]}] for i, t, d in m["rows"]]
    for title, link in m.get("urls", []):
        kb.append([{"text": title[:40], "url": link}])
    return {"inline_keyboard": kb} if kb else None


def api(method, _timeout=15, **params):
    """Calls one Bot API method. Returns the 'result' or None if it failed."""
    if not config.BOT_TOKEN:
        return None
    url = f"{config.TELEGRAM_API}/bot{config.BOT_TOKEN}/{method}"
    try:
        r = httpx.post(url, json=params, timeout=_timeout)
        d = r.json()
        if not d.get("ok"):
            log.error("Telegram %s failed: %s", method, d.get("description"))
            return None
        return d["result"]
    except (httpx.HTTPError, ValueError) as e:
        log.error("Telegram %s error: %s", method, e)
        return None


def send(m):
    OUTBOX.append(m)
    if not m["to"]:
        log.warning("No recipient for: %s", m["text"][:60])
        return False
    if config.DRY_RUN or not config.BOT_TOKEN:
        log.info("DRY_RUN → %s: %s", m["to"], m["text"].replace("\n", " | ")[:200])
        return True
    params = {"chat_id": int(m["to"]), "text": _html(m["text"])[:4096], "parse_mode": "HTML",
              "disable_web_page_preview": True}
    mk = _markup(m)
    if mk:
        params["reply_markup"] = mk
    if api("sendMessage", **params) is not None:
        return True
    params.pop("parse_mode")                      # formatting problem? retry as plain text
    params["text"] = _plain(m["text"])[:4096]
    return api("sendMessage", **params) is not None


def answer_callback(cb_id, text=None):
    """Stops the little spinner on the tapped button."""
    if cb_id:
        api("answerCallbackQuery", callback_query_id=cb_id, **({"text": text} if text else {}))


def clear_buttons(chat_id, message_id):
    """Removes the buttons from a message after they were used (prevents double taps)."""
    api("editMessageReplyMarkup", chat_id=int(chat_id), message_id=message_id, reply_markup={"inline_keyboard": []})


def set_commands():
    api("setMyCommands", commands=[
        {"command": "start", "description": "Start / main menu"},
        {"command": "menu", "description": "Show menu"},
        {"command": "help", "description": "Help"},
        {"command": "myid", "description": "Show my chat ID"},
        {"command": "stop", "description": "Stop reminders"}])
