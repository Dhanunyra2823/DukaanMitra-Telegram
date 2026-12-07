#!/usr/bin/env bash
# Daily backup of the shop database. Add to crontab:  0 2 * * * /path/to/deploy/backup.sh
cd "$(dirname "$0")/.."
mkdir -p backups
sqlite3 data/dukaanmitra.db ".backup backups/dukaanmitra-$(date +%F).db"
find backups -name "*.db" -mtime +30 -delete
echo "Backup done: backups/dukaanmitra-$(date +%F).db"
