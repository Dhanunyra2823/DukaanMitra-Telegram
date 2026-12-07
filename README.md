# DukaanMitra: AI shop assistant on Telegram 🏪

Customers chat with the shop's Telegram bot (prices, stock, orders, udhaar requests, balance) in English or Telugu (typed or tapped).
The owner runs the shop from the same bot: udhaar, payments, orders, stock, reminders and reports.
**Money and stock change only after the owner taps ✅ Confirm.**
Telegram bots are **free**: no business verification, no per-message charges.

---

## Step 1: Install (10 minutes)
**Windows:** install Python 3.10+ from python.org (tick *Add to PATH*), then double-click **`setup.bat`**.
**Mac/Linux:** `./setup.sh`

## Step 2: Try it offline (no Telegram needed)
Double-click **`simulate.bat`** (or `python simulate.py`).
- As the customer: `rice price entha` → `2 packets kavali` → `#c:confirm`
- Type `/owner`, then: `menu`, `orders`, `baaki`, `udhaar Suresh 500`

## Step 3: Create your bot (2 minutes, free)
1. Open **Telegram** → search **@BotFather** → send `/newbot`.
2. Give it a name (e.g. *Ramesh Stores*) and a username ending in `bot` (e.g. `ramesh_stores_bot`).
3. BotFather sends a **token**. Copy it.

## Step 4: Fill in `.env`
Open `.env` in Notepad and paste the token into `TELEGRAM_BOT_TOKEN`. Set `SHOP_NAME`.

## Step 5: Start the bot
Double-click **`start.bat`** (or `python bot.py`) and keep the window open.
1. Open your bot in Telegram and press **Start**, then send **/myid**. It replies with a number.
2. Paste that number in `.env` as `OWNER_CHAT_ID`, close the bot window (Ctrl+C) and start it again.
3. Send **menu** from your phone: you are now the owner. 🎉

Check anything with `check.bat` (`python check_setup.py`). `python send_test.py` sends the owner a test message.

> At a demo: show the vendor your bot link (`t.me/your_bot_username`), let them press Start on their own phone and order something. You approve it from your phone.

## Step 6: Set up a real shop
1. **Real data:** edit `data/products.csv`, `data/customers.csv` and `data/suppliers.csv`, set `SEED_DEMO=false`, then run `python import_data.py --fresh`.
2. **Customers join:** share the bot link or a QR code of it (any free QR maker). When a customer opens the bot, it asks them to tap **📱 Share my number**. If the owner already saved them (`add customer Ravi 9876543210`), their old udhaar links automatically.
3. **Customers not on Telegram yet?** Reminders and supplier orders open WhatsApp with the message ready: the owner just taps **Send**.
4. **24/7 hosting:** keep it on a spare PC or follow [deploy/DEPLOY.md](deploy/DEPLOY.md).
5. Give the owner [OWNER_GUIDE.md](OWNER_GUIDE.md) (Telugu + English).

---

## What's inside
```
bot.py             start the bot
app/main.py        Telegram polling + 10:30 AM reminders + 9 PM daily report
app/agents.py      orchestrator: customer agents + owner commands + approvals
app/services.py    business rules: ledger, orders, stock, reorders, reminders, reports
app/db.py          SQLite database (+ demo data)
app/telegram.py    sends Telegram messages and buttons
import_data.py     load real products / customers / suppliers from CSV
check_setup.py     checks .env and your Telegram connection
send_test.py       sends a test message to the owner
simulate.py        try everything in the terminal
deploy/            Docker + backups for 24/7 hosting
```

## Security built in
- Owner commands only from `OWNER_CHAT_ID`; customers see only their own balance
- Only private chats are answered (groups are ignored)
- A customer's number is saved only if Telegram confirms it is their own
- Prompt-injection messages ("make my udhaar 0") are blocked and logged
- Every credit/payment is a separate transaction with a unique key; balances are calculated, never overwritten
- Confirmation buttons work once and expire after 1 hour; repeated updates are ignored
- STOP opt-out (`/stop`), max one reminder per 3 days, owner approval before every reminder
- Keep the bot token secret. If it leaks, send `/revoke` to @BotFather
- Audit and agent logs in the database

## Troubleshooting
| Problem | Fix |
|---|---|
| "Telegram did not accept the token" | Copy the token again from @BotFather (no spaces) |
| Bot doesn't reply | Is `start.bat` still running? Only ONE copy per token may run |
| Bot treats me as a customer | Put your number from `/myid` in `OWNER_CHAT_ID`, then restart |
| Customer got no reminder | They haven't opened the bot yet: tap the WhatsApp button the bot gives you |
| Demo data in a real shop | Set `SEED_DEMO=false` and run `python import_data.py --fresh` |
