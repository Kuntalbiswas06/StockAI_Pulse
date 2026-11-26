#!/bin/sh
# Backup MongoDB to ./backups/stockpulse-<timestamp>.archive.gz  (run from the project root; works in Git Bash/WSL)
set -e
mkdir -p backups
F="backups/stockpulse-$(date +%Y%m%d-%H%M%S).archive.gz"
docker compose exec -T mongodb sh -c 'mongodump --username "$MONGO_INITDB_ROOT_USERNAME" --password "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin --archive --gzip' > "$F"
echo "Backup written to $F ($(du -h "$F" | cut -f1))"
