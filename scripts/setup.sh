#!/bin/sh
# Linux/macOS/WSL/Git Bash: create .env with random secrets
[ -f .env ] && { echo ".env already exists - not overwriting"; exit 0; }
rnd() { python3 -c "import secrets;print(secrets.token_urlsafe($1))" 2>/dev/null || head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c "$1"; }
sed -e "s|^API_KEY=.*|API_KEY=$(rnd 32)|" -e "s|^MONGO_INITDB_ROOT_PASSWORD=.*|MONGO_INITDB_ROOT_PASSWORD=$(rnd 18)|" -e "s|^REDIS_PASSWORD=.*|REDIS_PASSWORD=$(rnd 18)|" .env.example > .env
echo "Created .env. Edit SEC_USER_AGENT (your name + email) and your Telegram / Gmail settings."
