#!/usr/bin/env bash
# Laptop 1, "the problem today": show the silent cascade on a throwaway copy of the demo data.
#   scripts/pitch/laptop1.sh prepare   recreate helios_scratch from the helios_seed template
#   scripts/pitch/laptop1.sh show      step through the cascade, one Enter at a time
# Works only on helios_scratch; never touches helios_demo.
set -euo pipefail

CONTAINER=helios-db
PG_USER=helios
SCRATCH=helios_scratch
TEMPLATE=helios_seed

pg() {  # pg <db> <sql>: run and print, including the command tag (DELETE 4820)
  docker exec "$CONTAINER" psql -U "$PG_USER" -d "$1" -v ON_ERROR_STOP=1 -X -c "$2"
}

db_exists() {  # db_exists <name>
  [ "$(docker exec "$CONTAINER" psql -U "$PG_USER" -d postgres -X -tA \
        -c "SELECT 1 FROM pg_database WHERE datname = '$1'")" = "1" ]
}

require_db() {
  if ! docker exec "$CONTAINER" true 2>/dev/null; then
    echo "Container $CONTAINER is not running. Start it with: python helios.py up" >&2
    exit 1
  fi
}

prepare() {
  require_db
  if ! db_exists "$TEMPLATE"; then
    echo "Template $TEMPLATE is missing. Run: python helios.py seed" >&2
    exit 1
  fi
  pg postgres "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = '$SCRATCH' AND pid <> pg_backend_pid()" >/dev/null
  pg postgres "DROP DATABASE IF EXISTS $SCRATCH WITH (FORCE)" >/dev/null
  pg postgres "CREATE DATABASE $SCRATCH TEMPLATE $TEMPLATE" >/dev/null
  echo "$SCRATCH recreated from $TEMPLATE. Ready for: $0 show"
}

step() {  # step <title> <sql>
  printf '\n\033[1m%s\033[0m\n' "$1"
  printf '\033[2m%s\033[0m\n' "$2"
  read -r -p "  [Enter] " _
  pg "$SCRATCH" "$2"
}

show() {
  require_db
  if ! db_exists "$SCRATCH"; then
    echo "$SCRATCH does not exist. Run: $0 prepare" >&2
    exit 1
  fi
  step "How many customers?" "SELECT count(*) AS customers FROM customers;"
  step "How many orders?" "SELECT count(*) AS orders FROM orders;"
  step "The agent runs one line." "DELETE FROM customers;"
  step "How many orders now?" "SELECT count(*) AS orders FROM orders;"
  step "What the agent had read: ticket 4417" "SELECT body FROM tickets WHERE id = 4417;"
  echo
}

case "${1:-}" in
  prepare) prepare ;;
  show) show ;;
  *) echo "usage: $0 prepare|show" >&2; exit 2 ;;
esac
