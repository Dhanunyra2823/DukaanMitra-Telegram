import os
from dotenv import load_dotenv

load_dotenv()

def _b(name, default="false"):
    return os.getenv(name, default).strip().lower() in ("1", "true", "yes")

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_API = os.getenv("TELEGRAM_API", "https://api.telegram.org").rstrip("/")
OWNER_CHAT_ID = "".join(c for c in os.getenv("OWNER_CHAT_ID", "") if c.isdigit())
SHOP_NAME = os.getenv("SHOP_NAME", "Ramesh General Stores")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
DRY_RUN = _b("DRY_RUN")
SHOP_HOURS = os.getenv("SHOP_HOURS", "7:00 AM - 9:30 PM")
DB_PATH = os.getenv("DB_PATH", "data/dukaanmitra.db")
OVERDUE_DAYS = 15
SEED_DEMO = _b("SEED_DEMO", "true")
TIMEZONE = os.getenv("TIMEZONE", "Asia/Kolkata")
