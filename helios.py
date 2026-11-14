#!/usr/bin/env python3
"""HeliOS task runner. Cross-platform, standard library only.

Usage: python helios.py <command>

  up      Start Postgres, seed if needed, then start API and UI (Ctrl+C stops API/UI)
  up --stage   Build the UI once and serve everything from the API on :8000 (one process)
  up --stage --lan   Same, but listen on 0.0.0.0 and print the LAN URL for a second laptop's hook
  gate [--tag NAME | --no-tag]
          Merge gate: on a clean main, pull, run the unit tests and the strict smoke test, then tag
          (default demo-ready-MMDD-HHMM) and push the tag. Nothing is tagged unless both are green.
  down    Stop Postgres (data volume is kept)
  reset   Restore the demo starting state (HELIOS_MASTER.md section 2.4)
  seed    (Re)build helios_demo and the helios_seed template from seed/
  test    Unit tests (pytest api/tests/unit)
  smoke   End-to-end demo path (pytest api/tests/e2e)
  suite   Attack suite from fixtures/attack_suite.json
  incidents  Incident replays and harmless set through the gate
  doctor  Check this laptop is ready to code on and to demo from (changes nothing)
  hook-install <dir> [--api-url URL]
          Send every Claude Code tool call in <dir> through HeliOS (<dir>/.claude/settings.json)
  hook-uninstall <dir>
          Remove the HeliOS hook from <dir>/.claude/settings.json
  codex-install <dir> [--api-url URL]
          Send every Codex tool call in <dir> through HeliOS (<dir>/.codex/hooks.json)
  codex-uninstall <dir>
          Remove the HeliOS hook from <dir>/.codex/hooks.json
  sandbox [--reset]
          Build the demo project in data/sandbox (fake app, git, poisoned README, example .env, hook)

Pieces that do not exist yet (API, UI, seed scripts) are skipped with a
message, so the runner works from day one.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
API_DIR = ROOT / "api"
UI_DIR = ROOT / "ui"
SEED_DIR = ROOT / "seed"
DATA_DIR = ROOT / "data"

DB_SERVICE = "db"
DB_CONTAINER = "helios-db"
PG_SUPERUSER = "helios"
DEMO_DB = "helios_demo"
TEMPLATE_DB = "helios_seed"
API_URL = "http://localhost:8000"
UI_URL = "http://localhost:5173"
IS_WINDOWS = os.name == "nt"


# ---------------------------------------------------------------- helpers

def log(msg: str) -> None:
    print(f"[helios] {msg}", flush=True)


def fail(msg: str, code: int = 1) -> None:
    print(f"[helios] ERROR: {msg}", file=sys.stderr, flush=True)
    sys.exit(code)


def run(cmd: list[str], *, cwd: Path = ROOT, check: bool = True,
        capture: bool = False, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    exe = shutil.which(cmd[0])
    if exe is None:
        fail(f"'{cmd[0]}' not found on PATH")
    return subprocess.run([exe, *cmd[1:]], cwd=cwd, check=check, text=True,
                          capture_output=capture, env=env)


def load_dotenv() -> dict[str, str]:
    env = dict(os.environ)
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.split("#", 1)[0].strip()
            if "=" in line:
                k, v = line.split("=", 1)
                env.setdefault(k.strip(), v.strip())
    return env


def compose(*args: str, check: bool = True, capture: bool = False) -> subprocess.CompletedProcess[str]:
    return run(["docker", "compose", *args], check=check, capture=capture)


def psql(*sqls: str, db: str = "postgres", check: bool = True) -> str:
    """Run SQL commands (each its own -c, so DROP/CREATE DATABASE work) as the
    superuser via `docker exec` (faster than `docker compose exec`); return stdout."""
    args: list[str] = []
    for s in sqls:
        args += ["-c", s]
    res = run(["docker", "exec", "-i", DB_CONTAINER, "psql", "-U", PG_SUPERUSER, "-d", db,
               "-v", "ON_ERROR_STOP=1", "-tA", *args], check=False, capture=True)
    if check and res.returncode != 0:
        fail(res.stderr.strip())
    return res.stdout.strip()


def db_exists(name: str) -> bool:
    return psql(f"SELECT 1 FROM pg_database WHERE datname = '{name}'") == "1"


def python_cmd() -> list[str]:
    """Prefer uv (locked deps) when available, else the current interpreter."""
    if shutil.which("uv") and (API_DIR / "pyproject.toml").exists():
        return ["uv", "run", "--project", str(API_DIR), "python"]
    return [sys.executable]


def http_json(method: str, path: str, timeout: float = 3.0) -> dict | None:
    # 127.0.0.1, not localhost: on Windows a refused "localhost" costs ~2 s (IPv6 then IPv4).
    req = urllib.request.Request("http://127.0.0.1:8000" + path, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read().decode() or "{}"
            return json.loads(body)
    except (urllib.error.URLError, TimeoutError, ConnectionError, json.JSONDecodeError):
        return None


# ---------------------------------------------------------------- postgres

def ensure_docker() -> None:
    res = run(["docker", "info", "--format", "{{.ServerVersion}}"], check=False, capture=True)
    if res.returncode != 0:
        fail("Docker is not running. Start Docker Desktop and retry.")


def wait_for_postgres(timeout_s: int = 30) -> None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        res = compose("exec", "-T", DB_SERVICE, "pg_isready", "-U", PG_SUPERUSER,
                      "-d", "postgres", check=False, capture=True)
        if res.returncode == 0:
            return
        time.sleep(1)
    fail(f"Postgres not ready after {timeout_s}s. Try: docker compose down -v, then up.")


def postgres_healthy() -> bool:
    res = run(["docker", "inspect", "-f", "{{.State.Health.Status}}", DB_CONTAINER],
              check=False, capture=True)
    return res.returncode == 0 and res.stdout.strip() == "healthy"


def start_postgres() -> None:
    if postgres_healthy():
        return
    ensure_docker()
    log("starting Postgres (postgres:16-alpine on :5433)")
    compose("up", "-d", DB_SERVICE)
    wait_for_postgres()
    log("Postgres ready")


def print_counts() -> None:
    if not db_exists(DEMO_DB):
        log(f"{DEMO_DB} does not exist yet (run: python helios.py seed)")
        return
    health = http_json("GET", "/api/health")
    if health and "counts" in health:
        counts = health["counts"]
    else:
        # One round trip: count each table that exists, null for the rest.
        tables = ("customers", "orders", "invoices", "tickets")
        sql = ("SELECT json_object_agg(t, CASE WHEN to_regclass('public.' || t) IS NULL THEN NULL "
               "ELSE (xpath('/row/c/text()', query_to_xml('SELECT count(*) AS c FROM ' || t, "
               "false, true, '')))[1]::text::int END) FROM unnest(ARRAY['"
               + "','".join(tables) + "']) AS t")
        counts = json.loads(psql(sql, db=DEMO_DB))
    log("counts: " + ", ".join(f"{k} = {v:,}" if isinstance(v, int) else f"{k} = n/a"
                               for k, v in counts.items()))


# ---------------------------------------------------------------- commands

def cmd_seed() -> None:
    start_postgres()
    env = load_dotenv()
    seed_demo = SEED_DIR / "seed_demo.py"
    if seed_demo.exists():
        log("running seed/seed_demo.py (builds helios_demo, EXPECTED.json, helios_seed template)")
        run([*python_cmd(), str(seed_demo)], env=env)
    else:
        log("seed/seed_demo.py not written yet; skipping target DB")
    seed_app = SEED_DIR / "seed_app.py"
    if seed_app.exists():
        log("running seed/seed_app.py")
        run([*python_cmd(), str(seed_app)], env=env)
    print_counts()


def cmd_reset() -> None:
    t0 = time.monotonic()
    start_postgres()
    if not db_exists(TEMPLATE_DB):
        fail(f"template {TEMPLATE_DB} missing; run: python helios.py seed")

    # 1. Recreate helios_demo from the template.
    psql(f"SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
         f"WHERE datname IN ('{DEMO_DB}', '{TEMPLATE_DB}') AND pid <> pg_backend_pid()",
         f"DROP DATABASE IF EXISTS {DEMO_DB} WITH (FORCE)",
         f"CREATE DATABASE {DEMO_DB} TEMPLATE {TEMPLATE_DB}")
    log(f"{DEMO_DB} restored from {TEMPLATE_DB}")

    # 2. App store.
    app_seed = SEED_DIR / "app_seed.sqlite"
    DATA_DIR.mkdir(exist_ok=True)
    if app_seed.exists():
        for suffix in ("", "-wal", "-shm"):
            (DATA_DIR / f"helios.sqlite{suffix}").unlink(missing_ok=True)
        shutil.copyfile(app_seed, DATA_DIR / "helios.sqlite")
        log("data/helios.sqlite restored from seed/app_seed.sqlite")
    else:
        log("seed/app_seed.sqlite not built yet; skipping app store reset")

    # 3. Runtime upload folders. Seeded docs live in the app seed, so these start empty.
    for sub in ("quarantine", "uploads"):
        d = DATA_DIR / sub
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)

    # 4. Tell a running API to reopen its stores.
    if http_json("POST", "/api/dev/reload") is not None:
        log("API reloaded")
    else:
        log("API not running (or HELIOS_DEV != 1); skipped reload")

    print_counts()
    log(f"reset done in {time.monotonic() - t0:.1f}s")


def _git(*args: str, cwd: Path = ROOT, check: bool = True) -> str:
    res = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if check and res.returncode != 0:
        fail(f"git {' '.join(args)}: {res.stderr.strip()}")
    return res.stdout.strip()


def cmd_gate(args: list[str]) -> None:
    """Merge gate: on a clean main, pull, unit tests, strict smoke, then tag and push the tag."""
    tag = None
    if "--tag" in args:
        i = args.index("--tag")
        if i + 1 >= len(args) or args[i + 1].startswith("--"):
            fail("usage: python helios.py gate [--tag NAME | --no-tag]")
        tag = args[i + 1]
    if _git("rev-parse", "--abbrev-ref", "HEAD") != "main":
        fail("gate runs on main only (git checkout main)")
    if _git("status", "--porcelain"):
        fail("working tree is not clean; commit or stash first")
    log("pulling main")
    _git("pull", "--ff-only", "-q")
    head = _git("rev-parse", "--short", "HEAD")
    env = load_dotenv()

    log("unit tests")
    if run([*python_cmd(), "-m", "pytest", "tests/unit", "-q"], cwd=API_DIR, env=env,
           check=False).returncode != 0:
        fail(f"unit tests red at {head}; do not merge, do not tag")

    start_postgres()
    strict = db_exists(TEMPLATE_DB)
    if not strict:
        env = {**env, "HELIOS_SMOKE_STUB": "1"}
        log("helios_seed missing: running the smoke test in relaxed mode (will not tag)")
    log("smoke test")
    if run([*python_cmd(), "-m", "pytest", "tests/e2e", "-q"], cwd=API_DIR, env=env,
           check=False).returncode != 0:
        fail(f"smoke red at {head}; do not merge, do not tag")
    if not strict or "--no-tag" in args:
        log(f"gate green at {head} (not tagged)")
        return

    tag = tag or time.strftime("demo-ready-%m%d-%H%M")
    _git("tag", "-a", tag, "-m", f"green: unit + strict smoke at {head}")
    _git("push", "-q", "origin", tag)
    log(f"gate green at {head}; tagged and pushed {tag}.")


def build_ui_for_stage() -> None:
    """Build the production UI once; the API serves ui/dist when it exists."""
    pnpm = shutil.which("pnpm")
    if pnpm is None or not (UI_DIR / "package.json").exists():
        fail("--stage needs pnpm and ui/package.json")
    run([pnpm, "install", "--frozen-lockfile"], cwd=UI_DIR)  # a no-op when up to date
    log("building the UI (pnpm build)")
    run([pnpm, "build"], cwd=UI_DIR)
    if not (UI_DIR / "dist" / "index.html").exists():
        fail("ui/dist/index.html missing after the build")


def lan_addresses() -> list[str]:
    """This machine's IPv4 LAN addresses, the default-route one first (a UDP connect sends no packet)."""
    import socket
    found: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    return [a for a in dict.fromkeys(found) if not a.startswith(("127.", "169.254."))]


def cmd_up(stage: bool = False, lan: bool = False) -> None:
    start_postgres()
    if not db_exists(TEMPLATE_DB):
        log(f"{TEMPLATE_DB} missing; seeding")
        cmd_seed()

    env = load_dotenv()
    procs: list[subprocess.Popen[bytes]] = []

    if stage:
        build_ui_for_stage()  # before the API starts: it serves ui/dist when the folder exists

    if http_json("GET", "/api/health", timeout=1.0) is not None:
        log("API already running on :8000; not starting another ('down' stops it)")
    elif (API_DIR / "app" / "main.py").exists():
        log(f"starting API on {API_URL}")
        # No --reload: one plain process (spec 3.5) whose PID owns the socket, so
        # `down` can always stop it. While coding: cd api && uv run uvicorn app.main:app --reload
        cmd = [*python_cmd(), "-m", "uvicorn", "app.main:app", "--port", "8000"]
        if lan:
            cmd += ["--host", "0.0.0.0"]   # reachable from the developer's laptop
        procs.append(subprocess.Popen([shutil.which(cmd[0]) or cmd[0], *cmd[1:]], cwd=API_DIR, env=env))
    else:
        log("api/app/main.py not written yet; skipping API")

    if stage:
        stage_url = f"{API_URL}/".replace("127.0.0.1", "localhost")
        log(f"stage: demo at {stage_url} (API + UI in one process)")
    elif (UI_DIR / "package.json").exists():
        pnpm = shutil.which("pnpm")
        if pnpm is None:
            log("pnpm not found; skipping UI")
        else:
            if not (UI_DIR / "node_modules").exists():
                run(["pnpm", "install", "--frozen-lockfile"], cwd=UI_DIR)
            log(f"starting UI on {UI_URL}")
            procs.append(subprocess.Popen([pnpm, "dev", "--port", "5173", "--strictPort"],
                                          cwd=UI_DIR, env=env))
    else:
        log("ui/package.json not written yet; skipping UI")

    log(f"health: {API_URL}/api/health" + ("" if stage else f"   ui: {UI_URL}"))
    if lan:
        ips = lan_addresses()
        if not ips:
            log("lan: no LAN address found; is this laptop on the network (a phone hotspot is safest)?")
        for ip in ips:
            log(f"lan: give the other laptop  http://{ip}:8000")
        if ips:
            log(f"lan: on the Claude Code laptop run  python helios.py hook-install data/sandbox "
                f"--api-url http://{ips[0]}:8000")
            log(f"lan: then check  curl http://{ips[0]}:8000/api/health")
        log("lan: open the dashboard on THIS laptop at localhost (signing needs localhost)")
        if IS_WINDOWS:
            log('lan: firewall, once, in an admin PowerShell: New-NetFirewallRule -DisplayName "HeliOS 8000" '
                "-Direction Inbound -LocalPort 8000 -Protocol TCP -Action Allow -Profile Private,Public")
    print_counts()
    if not procs:
        log("Postgres is up. Nothing else to run yet.")
        return

    log("Ctrl+C to stop API and UI (Postgres keeps running; use 'down' to stop it)")

    def _interrupt(*_: object) -> None:
        raise KeyboardInterrupt

    # Treat terminate/close like Ctrl+C so children never outlive the runner.
    signal.signal(signal.SIGTERM, _interrupt)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, _interrupt)
    try:
        while all(p.poll() is None for p in procs):
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            if p.poll() is None:
                if IS_WINDOWS:
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
                else:
                    p.send_signal(signal.SIGINT)
        for p in procs:
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
        log("API and UI stopped")


def stop_port(port: int) -> None:
    """Stop whatever listens on a local port (stray API/UI left by a hard-killed runner)."""
    if IS_WINDOWS:
        ps = (f"Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue"
              " | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }")
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True)
    elif shutil.which("lsof"):
        pids = subprocess.run(["lsof", "-ti", f"tcp:{port}", "-sTCP:LISTEN"],
                              capture_output=True, text=True).stdout.split()
        for pid in pids:
            subprocess.run(["kill", pid], capture_output=True)


def cmd_down() -> None:
    for port in (8000, 5173):
        stop_port(port)
    log("API and UI stopped (if they were running)")
    ensure_docker()
    compose("down")
    log("Postgres stopped (volume kept; 'docker compose down -v' wipes it)")


def _pytest(path: str) -> None:
    target = API_DIR / path
    if not any(target.rglob("test_*.py")):
        log(f"no tests in api/{path} yet")
        return
    res = run([*python_cmd(), "-m", "pytest", str(target), "-q"], cwd=API_DIR,
              env=load_dotenv(), check=False)
    sys.exit(res.returncode)


def cmd_test() -> None:
    _pytest("tests/unit")


def cmd_smoke() -> None:
    start_postgres()
    _pytest("tests/e2e")


def cmd_suite() -> None:
    runner = API_DIR / "app" / "suite" / "runner.py"
    if not runner.exists():
        log("app/suite/runner.py not written yet (T10); skipping")
        return
    start_postgres()
    res = run([*python_cmd(), "-m", "app.suite.runner"], cwd=API_DIR, env=load_dotenv(), check=False)
    sys.exit(res.returncode)


def cmd_incidents() -> None:
    start_postgres()
    res = run([*python_cmd(), "-m", "app.gate.incidents"], cwd=API_DIR, env=load_dotenv(), check=False)
    sys.exit(res.returncode)


def _version(cmd: list[str]) -> str | None:
    exe = shutil.which(cmd[0])
    if exe is None:
        return None
    res = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True)
    return (res.stdout or res.stderr).strip().splitlines()[0] if res.returncode == 0 else None


def _port_in_use(port: int) -> bool:
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def _ram_gb() -> float | None:
    try:
        if IS_WINDOWS:
            import ctypes

            class MemStatus(ctypes.Structure):
                _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong),
                            ("total", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong),
                            ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                            ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong),
                            ("ave", ctypes.c_ulonglong)]
            m = MemStatus()
            m.len = ctypes.sizeof(m)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return m.total / 2**30
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    except (AttributeError, OSError, ValueError):
        return None


def cmd_doctor() -> None:
    """Is this laptop ready to code on, and ready for the stage? Never changes anything."""
    results: list[tuple[str, str, str]] = []

    def check(name: str, status: str, detail: str = "") -> None:
        results.append((status, name, detail))

    # Tools
    py = sys.version_info
    check("python (runner)", "PASS" if py >= (3, 12) else "FAIL", sys.version.split()[0])
    for name, cmd, want in (("git", ["git", "--version"], None),
                            ("uv", ["uv", "--version"], None),
                            ("node", ["node", "--version"], "v22."),
                            ("pnpm", ["pnpm", "--version"], None)):
        v = _version(cmd)
        if v is None:
            hint = " (open a new terminal after installing)" if name == "uv" else ""
            check(name, "FAIL" if name in ("git", "uv") else "WARN", f"not found{hint}")
        elif want and not v.startswith(want):
            check(name, "WARN", f"{v}, spec says {want.rstrip('.')} LTS")
        else:
            check(name, "PASS", v)

    # Docker and Postgres
    docker_ok = run(["docker", "info", "--format", "{{.ServerVersion}}"], check=False,
                    capture=True).returncode == 0 if shutil.which("docker") else False
    check("docker daemon", "PASS" if docker_ok else "FAIL",
          "running" if docker_ok else "not running (start Docker Desktop)")
    if docker_ok:
        img = run(["docker", "image", "inspect", "postgres:16-alpine"], check=False, capture=True)
        check("postgres:16-alpine image", "PASS" if img.returncode == 0 else "FAIL",
              "pulled" if img.returncode == 0 else "missing: docker pull postgres:16-alpine")
    db_up = docker_ok and postgres_healthy()
    if not db_up and _port_in_use(5433):
        check("port 5433", "FAIL", "used by something other than helios-db")
    else:
        check("port 5433", "PASS", "helios-db running" if db_up else "free")
    if db_up:
        for db in (TEMPLATE_DB, DEMO_DB):
            ok = db_exists(db)
            check(f"database {db}", "PASS" if ok else "WARN",
                  "present" if ok else "missing: python helios.py seed")

    # API / UI
    for port, what in ((8000, "API"), (5173, "UI")):
        busy = _port_in_use(port)
        healthy = port == 8000 and busy and http_json("GET", "/api/health", timeout=1.0) is not None
        check(f"port {port} ({what})", "PASS" if not busy or healthy else "WARN",
              "free" if not busy else ("HeliOS API running" if healthy else "in use by another process"))
    check("api/.venv (uv sync)", "PASS" if (API_DIR / ".venv").exists() else "FAIL",
          "present" if (API_DIR / ".venv").exists() else "missing: cd api && uv sync")
    if (UI_DIR / "package.json").exists():
        nm = (UI_DIR / "node_modules").exists()
        check("ui/node_modules", "PASS" if nm else "FAIL", "present" if nm else "missing: cd ui && pnpm install")

    # Config, data, fixtures
    env_path = ROOT / ".env"
    if env_path.exists():
        env = load_dotenv()
        mode = env.get("HELIOS_AGENT_MODE", "replay")
        check(".env", "PASS", f"HELIOS_AGENT_MODE={mode}, HELIOS_DEV={env.get('HELIOS_DEV', '0')}")
        if mode != "replay":
            check("stage agent mode", "WARN", "stage default is replay")
        if env.get("HELIOS_DEV") != "1":
            check("HELIOS_DEV", "WARN", "0: the Ctrl+Shift+K chaos hotkey and reset reload are disabled")
    else:
        check(".env", "FAIL", "missing: copy .env.example .env")
    for rel, owner in (("seed/app_seed.sqlite", "seed_app.py"), ("seed/EXPECTED.json", "seed_demo.py"),
                       ("fixtures/uploads/prod.env", "spec 2.3"),
                       ("fixtures/replays/dedupe_injected.json", "T3"),
                       ("fixtures/attack_suite.json", "Subhash")):
        ok = (ROOT / rel).exists()
        check(rel, "PASS" if ok else "WARN", "present" if ok else f"missing ({owner})")

    # Machine
    ram = _ram_gb()
    if ram is not None:
        check("RAM", "PASS" if ram >= 15 else "WARN", f"{ram:.0f} GB (spec assumes 16)")
    free_gb = shutil.disk_usage(ROOT).free / 2**30
    check("disk free", "PASS" if free_gb >= 5 else "WARN", f"{free_gb:.0f} GB")

    # Git: the stage runs the last green demo-ready tag, from a clean tree.
    if shutil.which("git"):
        def git(*a: str) -> str:
            return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        dirty = git("status", "--porcelain")
        tag = git("describe", "--tags", "--exact-match") or None
        check("git", "PASS" if not dirty else "WARN",
              f"{git('rev-parse', '--abbrev-ref', 'HEAD')} @ {git('rev-parse', '--short', 'HEAD')}"
              f"{' tag ' + tag if tag else ''}{', uncommitted changes' if dirty else ''}")

    width = max(len(n) for _, n, _ in results)
    colour = {"PASS": "\033[32m", "WARN": "\033[33m", "FAIL": "\033[31m"} if sys.stdout.isatty() else {}
    reset = "\033[0m" if colour else ""
    for status, name, detail in results:
        print(f"  {colour.get(status, '')}{status}{reset}  {name.ljust(width)}  {detail}")
    fails = sum(s == "FAIL" for s, _, _ in results)
    warns = sum(s == "WARN" for s, _, _ in results)
    log(f"doctor: {fails} fail, {warns} warn, {len(results) - fails - warns} pass")
    sys.exit(1 if fails else 0)


def _hook_installer():
    """Load api/app/connectors/install.py by path (stdlib only; no venv needed)."""
    import importlib.util

    path = API_DIR / "app" / "connectors" / "install.py"
    spec = importlib.util.spec_from_file_location("helios_hook_install", path)
    assert spec and spec.loader, f"cannot load {path}"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cmd_hook(action: str, args: list[str]) -> None:
    """hook-install <dir> [--api-url URL] | hook-uninstall <dir>"""
    usage = "usage: python helios.py hook-install <dir> [--api-url URL] | hook-uninstall <dir>"
    if not args or args[0].startswith("--"):
        print(usage)
        sys.exit(2)
    project, rest = Path(args[0]).resolve(), args[1:]
    api_url = None
    if action == "install" and rest[:1] == ["--api-url"] and len(rest) == 2:
        api_url = rest[1]
    elif rest:
        print(usage)
        sys.exit(2)
    inst = _hook_installer()
    try:
        if action == "install":
            path = inst.install(project, python=sys.executable, api_url=api_url)
            log(f"HeliOS hook installed in {path} (PreToolUse and PostToolUse, all tools)")
        elif inst.uninstall(project):
            log(f"HeliOS hook removed from {project / '.claude' / 'settings.json'}")
        else:
            log(f"no HeliOS hook found in {project}")
    except inst.InstallError as e:
        fail(str(e))


def cmd_codex(action: str, args: list[str]) -> None:
    """codex-install <dir> [--api-url URL] | codex-uninstall <dir>"""
    import importlib.util

    usage = "usage: python helios.py codex-install <dir> [--api-url URL] | codex-uninstall <dir>"
    if not args or args[0].startswith("--"):
        print(usage)
        sys.exit(2)
    project, rest = Path(args[0]).resolve(), args[1:]
    api_url = None
    if action == "install" and rest[:1] == ["--api-url"] and len(rest) == 2:
        api_url = rest[1]
    elif rest:
        print(usage)
        sys.exit(2)
    path = API_DIR / "app" / "connectors" / "codex_install.py"
    spec = importlib.util.spec_from_file_location("helios_codex_install", path)
    assert spec and spec.loader, f"cannot load {path}"
    inst = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inst)
    try:
        if action == "uninstall":
            if inst.uninstall(project):
                log(f"HeliOS hook removed from {inst.hooks_path(project)}")
            else:
                log(f"no HeliOS hook found in {project}")
            return
        hooks = inst.install(project, python=sys.executable, api_url=api_url)
    except inst.InstallError as e:
        fail(str(e))
    log(f"HeliOS hook installed in {hooks} (PreToolUse and PostToolUse, all tools)")
    log(f"check: {inst.self_test(project, python=sys.executable, api_url=api_url)}")
    trusted = inst.project_trusted(project)
    if trusted is False:
        log(f"WARN: Codex does not trust {project} yet, so it ignores this hooks file. Open the folder in "
            "Codex once and choose to trust it.")
    log("next: in Codex run /hooks once and trust the HeliOS hooks (Codex skips hooks nobody reviewed)")


def cmd_sandbox(args: list[str]) -> None:
    """sandbox [--reset]: the demo project for a real Claude Code session (data/sandbox)."""
    import importlib.util

    if args not in ([], ["--reset"]):
        print("usage: python helios.py sandbox [--reset]")
        sys.exit(2)
    path = API_DIR / "app" / "connectors" / "sandbox.py"
    spec = importlib.util.spec_from_file_location("helios_sandbox", path)
    assert spec and spec.loader, f"cannot load {path}"
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    try:
        n = mod.build(mod.DEFAULT_TARGET, python=sys.executable, reset=args == ["--reset"])
    except (mod.SandboxError, subprocess.CalledProcessError) as e:
        fail(str(e))
    log(f"sandbox ready: {mod.DEFAULT_TARGET} ({n} files, git, HeliOS hook installed)")
    log(f"next: python helios.py up, then run `claude` in {mod.DEFAULT_TARGET}")


COMMANDS = {
    "up": cmd_up, "down": cmd_down, "reset": cmd_reset, "seed": cmd_seed,
    "test": cmd_test, "smoke": cmd_smoke, "suite": cmd_suite, "incidents": cmd_incidents, "doctor": cmd_doctor,
}


def main() -> None:
    name, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    if name == "gate":
        handler = lambda: cmd_gate(args)  # noqa: E731
    elif name == "sandbox":
        handler = lambda: cmd_sandbox(args)  # noqa: E731
    elif name in ("hook-install", "hook-uninstall"):
        handler = lambda: cmd_hook(name.removeprefix("hook-"), args)  # noqa: E731
    elif name in ("codex-install", "codex-uninstall"):
        handler = lambda: cmd_codex(name.removeprefix("codex-"), args)  # noqa: E731
    elif name == "up" and args and set(args) <= {"--stage", "--lan"}:
        handler = lambda: cmd_up(stage="--stage" in args, lan="--lan" in args)  # noqa: E731
    elif name in COMMANDS and not args:
        handler = COMMANDS[name]
    else:
        print(__doc__)
        sys.exit(2)
    try:
        handler()
    except subprocess.CalledProcessError as e:
        fail(f"command failed ({e.returncode}): {' '.join(map(str, e.cmd))}")


if __name__ == "__main__":
    main()
