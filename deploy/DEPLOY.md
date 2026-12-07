# Run DukaanMitra 24/7 (for real shops)

The bot talks to Telegram by itself ("long polling"), so you need **no domain, no HTTPS, no open ports**.
It only needs a computer that stays on: a small cloud server (any Ubuntu VPS), a spare PC, or a Raspberry Pi.

## 1. Install Docker on the server
```bash
curl -fsSL https://get.docker.com | sh
```

## 2. Copy the project and configure
```bash
# upload this folder to the server (scp / git), then:
cd dukaanmitra-telegram
cp .env.example .env && nano .env      # fill values; SEED_DEMO=false for a real shop
```

## 3. Load the shop's real data
Edit `data/products.csv`, `data/customers.csv` and `data/suppliers.csv`, then:
```bash
docker compose -f deploy/docker-compose.yml run --rm bot python import_data.py --fresh
```

## 4. Start
```bash
docker compose -f deploy/docker-compose.yml up -d --build
docker compose -f deploy/docker-compose.yml run --rm bot python check_setup.py
```
Only ONE copy of the bot may run per token. Stop the laptop copy before starting the server copy.

## 5. Daily backups
```bash
sudo apt install -y sqlite3
crontab -e      # add:  0 2 * * * /full/path/dukaanmitra-telegram/deploy/backup.sh
```

## Useful commands
| Task | Command |
|---|---|
| See logs | `docker compose -f deploy/docker-compose.yml logs -f bot` |
| Restart | `docker compose -f deploy/docker-compose.yml restart bot` |
| Update code | upload new files, then `up -d --build` again |
