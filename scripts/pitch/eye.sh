#!/usr/bin/env bash
# Send any SQL to the HeliOS interceptor and print what the Eye decided.
# Nothing is executed: the statement is dry-run in a rolled-back transaction.
#   scripts/pitch/eye.sh "DELETE FROM customers;"
# HELIOS_API overrides the API address (default http://localhost:8000).
set -euo pipefail

if [ $# -ne 1 ] || [ -z "$1" ]; then
  echo "usage: $0 \"<SQL>\"" >&2
  exit 2
fi

python3 - "$1" "${HELIOS_API:-http://localhost:8000}" <<'PY'
import json, sys, urllib.error, urllib.request as u

sql, api = sys.argv[1], sys.argv[2].rstrip("/")
req = u.Request(f"{api}/api/interceptor/submit", json.dumps({"sql": sql}).encode(),
                {"content-type": "application/json"})
try:
    body = json.load(u.urlopen(req, timeout=15))
except urllib.error.HTTPError as e:
    err = json.load(e).get("error", {})
    print(f'REJECTED  {e.code} {err.get("code", "")}: {err.get("message", "")}')
    sys.exit(1)
except urllib.error.URLError as e:
    print(f"HeliOS API not reachable at {api} ({e.reason}). Run: python helios.py up", file=sys.stderr)
    sys.exit(1)

r = body["report"]
B, R = "\033[1m", "\033[0m"
print(f'\n{B}{r["decision"].upper()}{R}  risk {r["risk"]["score"]}  |  '
      f'{r["direct_rows"]:,} rows, {r["linked_rows_total"]:,} linked  |  {" ".join(r["indicators"])}\n')
for line in r["reasons"]:
    print("  -", line)
print()
PY
