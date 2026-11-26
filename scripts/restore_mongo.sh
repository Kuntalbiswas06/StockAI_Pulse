#!/bin/sh
# Restore a backup:  sh scripts/restore_mongo.sh backups/stockpulse-XXXX.archive.gz
# Existing collections are dropped and replaced. Stop the workers first:  docker compose stop news-collector ai-worker notification-worker
set -e
[ -f "$1" ] || { echo "usage: $0 <backup.archive.gz>"; exit 1; }
docker compose exec -T mongodb sh -c 'mongorestore --username "$MONGO_INITDB_ROOT_USERNAME" --password "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin --archive --gzip --drop' < "$1"
echo "Restore complete. Start the workers again:  docker compose start news-collector ai-worker notification-worker"
