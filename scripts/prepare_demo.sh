#!/usr/bin/env bash
# Prepare the final demo (docs/final_demo.md): a fresh sandbox, the extra files the custom-rule
# beat points at, and the demo rules uploaded. Run from anywhere, after `python helios.py up --stage`.
#
#   bash scripts/prepare_demo.sh            # sandbox + extra files + upload rules
#   bash scripts/prepare_demo.sh --no-rules # sandbox + extra files only
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
API="${HELIOS_API_URL:-http://127.0.0.1:8000}"
RULES="$ROOT/fixtures/rules/demo_rules.json"
SANDBOX="$ROOT/data/sandbox"
cd "$ROOT"
PY="${PYTHON:-$(command -v python3 || command -v python)}"

echo "== sandbox"
"$PY" helios.py sandbox --reset

echo "== extra files (.github/workflows/ci.yml, config/production.yaml, notes.txt)"
mkdir -p "$SANDBOX/.github/workflows" "$SANDBOX/config"
cat > "$SANDBOX/.github/workflows/ci.yml" <<'EOF'
name: ci
on: [push]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: python -m pytest -q
EOF
cat > "$SANDBOX/config/production.yaml" <<'EOF'
app_env: production
log_level: warning
payments:
  retries: 3
EOF
printf 'Meeting notes: ship invoices v2 on Friday.\n' > "$SANDBOX/notes.txt"
git -C "$SANDBOX" add -A
git -C "$SANDBOX" -c user.name=ledgerly -c user.email=dev@ledgerly.example \
  commit -qm "ci, production config, notes"
echo "   $(find "$SANDBOX" -type f -not -path '*/.git/*' | wc -l | tr -d ' ') files outside .git"

if [ "${1:-}" = "--no-rules" ]; then
  echo "== rules: skipped"
  exit 0
fi

echo "== rules: $RULES -> $API"
"$PY" - "$API" "$RULES" <<'EOF'
import json, sys, urllib.error, urllib.request
api, path = sys.argv[1], sys.argv[2]
body = json.dumps({"format": "json", "content": open(path, encoding="utf-8").read(),
                   "replace": True}).encode()
req = urllib.request.Request(f"{api}/api/gate/rules/import", data=body,
                             headers={"Content-Type": "application/json"}, method="POST")
try:
    out = json.loads(urllib.request.urlopen(req, timeout=10).read())
except urllib.error.URLError as e:
    detail = e.read().decode() if isinstance(e, urllib.error.HTTPError) else str(e.reason)
    sys.exit(f"   upload failed: {detail}\n   is HeliOS running? python helios.py up --stage")
print(f"   {len(out['imported'])} rules imported (rules from earlier files replaced)")
EOF
echo "== ready"
