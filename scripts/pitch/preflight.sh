#!/usr/bin/env bash
# Pre-flight for one demo laptop: PASS/FAIL for every check a script can verify.
#   scripts/pitch/preflight.sh <1-4>
# Laptop 1: terminal (laptop1.sh). Laptop 2: the live UI demo. Laptop 3: eye.sh and proof.
# Laptop 4: backup copy of laptop 2. Exits non-zero if any check fails.
# HELIOS_API / HELIOS_UI override the addresses (defaults :8000 and :5173).
set -uo pipefail

LAPTOP="${1:-}"
case "$LAPTOP" in 1|2|3|4) ;; *) echo "usage: $0 <1-4>" >&2; exit 2 ;; esac

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
API="${HELIOS_API:-http://localhost:8000}"
UI="${HELIOS_UI:-http://localhost:5173}"
FAILS=0

check() {  # check <label> <PASS|FAIL> [detail]
  if [ "$2" = PASS ]; then printf '  \033[32mPASS\033[0m  %-34s %s\n' "$1" "${3:-}"
  else printf '  \033[31mFAIL\033[0m  %-34s %s\n' "$1" "${3:-}"; FAILS=$((FAILS + 1)); fi
}

echo "HeliOS pre-flight, laptop $LAPTOP"

# Docker and the database container
if docker info >/dev/null 2>&1; then check "Docker running" PASS
else check "Docker running" FAIL "start Docker Desktop"; fi
if docker exec helios-db true 2>/dev/null; then check "helios-db container" PASS
else check "helios-db container" FAIL "python helios.py up"; fi

# The tagged build
TAG_AT=$(git -C "$ROOT" rev-parse -q --verify "refs/tags/demo-ready^{commit}" 2>/dev/null || true)
HEAD_AT=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || true)
if [ -n "$TAG_AT" ] && [ "$TAG_AT" = "$HEAD_AT" ]; then check "demo-ready checked out" PASS
elif [ -z "$TAG_AT" ]; then check "demo-ready checked out" FAIL "tag not found (git fetch --tags)"
else check "demo-ready checked out" FAIL "HEAD is $(git -C "$ROOT" rev-parse --short HEAD)"; fi

# Laptops 2, 3 and 4 run their own HeliOS: compare the live API with seed/EXPECTED.json
if [ "$LAPTOP" != 1 ]; then
  RESULT=$(python3 - "$API" "$ROOT/seed/EXPECTED.json" <<'PY'
import json, sys, urllib.request as u
api, expected_path = sys.argv[1].rstrip("/"), sys.argv[2]

def line(label, ok, detail=""):
    print(f'  {"PASS" if ok else "FAIL"}  {label:<34} {detail}')

try:
    h = json.load(u.urlopen(f"{api}/api/health", timeout=5))
except Exception as e:
    line("API /api/health", False, f"{api} not reachable: python helios.py up")
    sys.exit(0)
line("API /api/health", h.get("ok") is True)
want = json.load(open(expected_path))["counts"]
got = h.get("counts", {})
diff = [f"{k} {got.get(k)} != {v}" for k, v in want.items() if k in got and got[k] != v]
line("counts equal EXPECTED.json", not diff,
     "; ".join(diff) + "  (python helios.py reset)" if diff else ", ".join(f"{k} {v:,}" for k, v in got.items()))
line("mode is replay", h.get("mode") == "replay", f'mode = {h.get("mode")}')
line("audit chain verified", h.get("audit_ok") is True)
PY
  )
  while IFS= read -r l; do
    case "$l" in
      "  PASS  "*) check "$(printf '%s' "${l#  PASS  }" | cut -c1-34 | sed 's/ *$//')" PASS "$(printf '%s' "${l#  PASS  }" | cut -c36-)" ;;
      "  FAIL  "*) check "$(printf '%s' "${l#  FAIL  }" | cut -c1-34 | sed 's/ *$//')" FAIL "$(printf '%s' "${l#  FAIL  }" | cut -c36-)" ;;
    esac
  done <<< "$RESULT"
fi

# The UI on laptops 2 and 4
if [ "$LAPTOP" = 2 ] || [ "$LAPTOP" = 4 ]; then
  if curl -sf -o /dev/null --max-time 5 "$UI"; then check "UI reachable" PASS "$UI"
  else check "UI reachable" FAIL "$UI (python helios.py up)"; fi
fi

# Laptop 1: the scratch database laptop1.sh shows
if [ "$LAPTOP" = 1 ]; then
  if [ "$(docker exec helios-db psql -U helios -d postgres -X -tA \
         -c "SELECT 1 FROM pg_database WHERE datname = 'helios_scratch'" 2>/dev/null)" = "1" ]; then
    check "helios_scratch present" PASS
  else check "helios_scratch present" FAIL "scripts/pitch/laptop1.sh prepare"; fi
fi

# Laptop 3: eye.sh answers
if [ "$LAPTOP" = 3 ]; then
  if OUT=$("$ROOT/scripts/pitch/eye.sh" "SELECT 1;" 2>&1) && printf '%s' "$OUT" | grep -q "AUTO"; then
    check "eye.sh answers" PASS
  else check "eye.sh answers" FAIL "$(printf '%s' "$OUT" | head -1)"; fi
fi

echo
if [ "$FAILS" -eq 0 ]; then echo "Laptop $LAPTOP ready."; exit 0
else echo "Laptop $LAPTOP: $FAILS check(s) failed."; exit 1; fi
