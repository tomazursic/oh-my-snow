#!/usr/bin/env bash
# Usage: ./start.sh        send Telegram digest, then serve the page
#        ./start.sh web    only serve the page
#        ./start.sh bot    only send the digest
#        ./start.sh dry    print the digest, send nothing
set -euo pipefail
cd "$(dirname "$0")"

if [ -f .env ]; then
  set -a; . ./.env; set +a
fi
PORT="${PORT:-8000}"

bot() {
  : "${TELEGRAM_TOKEN:?missing in .env}" "${TELEGRAM_CHAT_ID:?missing in .env}"
  python3 snowbot.py
}
web() {
  echo "Serving http://localhost:$PORT"
  python3 -m http.server "$PORT"
}

case "${1:-all}" in
  web) web ;;
  bot) bot ;;
  dry) DRY_RUN=1 python3 snowbot.py ;;
  all) bot; web ;;
  *) sed -n '2,5p' "$0"; exit 1 ;;
esac
