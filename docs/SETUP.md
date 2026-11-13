# Laptop setup

Do this once on every laptop. It takes about 15 minutes, most of it downloads. When you are done, the checklist at the bottom must pass **with Wi-Fi off**.

## 1. Install the tools

| Tool | Version | Windows | macOS |
|---|---|---|---|
| Git | any recent | `winget install Git.Git` | `xcode-select --install` |
| Docker Desktop | any recent, running | `winget install Docker.DockerDesktop` | `brew install --cask docker` |
| uv | 0.13 or newer | `winget install astral-sh.uv` | `brew install uv` |
| Node | 22 LTS | `winget install OpenJS.NodeJS.LTS` | `brew install node@22` |
| pnpm | 10 | `corepack enable pnpm` | `corepack enable pnpm` |
| GitHub CLI (optional) | any | `winget install GitHub.cli` | `brew install gh` |

You do **not** need to install Python yourself. `uv` reads `api/.python-version` and downloads Python 3.12 into its own cache. The task runner `helios.py` uses only the standard library and runs on any Python 3.12 or newer.

After a `winget` install, **open a new terminal** so the new PATH is picked up.

## 2. Clone and configure

```bash
git clone https://github.com/Subhash-2910/HeliOS.git
cd HeliOS
cp .env.example .env          # Windows PowerShell: copy .env.example .env
```

Put your LLM key in `.env` if you have one. Nothing on the demo path needs it.

## 3. Warm every cache (needs internet, once)

```bash
docker pull postgres:16-alpine
cd api && uv sync && cd ..            # Python 3.12 + locked deps
cd ui && pnpm install && cd ..
```

Playwright browsers (Rohan's machine and both demo laptops): `cd ui && pnpm exec playwright install chromium`.

## 4. Run it

```bash
python helios.py up       # Postgres :5433, API :8000, UI :5173. Ctrl+C stops API and UI
python helios.py reset    # restore the demo state; prints the counts
python helios.py test     # unit tests
python helios.py down     # stop everything (data volume is kept)
```

**Stage mode** (one process, no dev server): `python helios.py up --stage` builds the UI once and serves it
from the API, so the whole demo runs from **http://localhost:8000** (use `localhost`, not `127.0.0.1`).
Run `python helios.py reset` afterwards to restore the starting state.

While coding the API with auto-reload, run it yourself instead of through `up`:

```bash
cd api && uv run uvicorn app.main:app --reload --port 8000
```

## 5. Checklist (Wi-Fi off)

- [ ] `python helios.py doctor` reports **0 fail** (it changes nothing; run it any time)
- [ ] `python helios.py up` ends with the health URL, and http://localhost:8000/api/health returns JSON
- [ ] `python helios.py reset` prints `customers = 4,820, orders = 19,302` in under 10 s
- [ ] `python helios.py test` is green
- [ ] UI opens on http://localhost:5173
- [ ] `python helios.py down` leaves nothing on ports 8000 and 5173

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Docker is not running` | Start Docker Desktop and wait for "Engine running" |
| `uv: command not found` right after installing | Open a new terminal |
| Port 5433 already in use | Another Postgres is running. Stop it, or change the host port in `docker-compose.yml` locally (do not commit that change) |
| Port 8000 busy after a crash | `python helios.py down` stops stray API and UI processes |
| Postgres will not become ready | `docker compose down -v`, then `python helios.py up` and `python helios.py seed` (about 60 s) |
| Requests to `localhost` hang about 2 s on Windows | Windows tries IPv6 first. Use `127.0.0.1` in scripts |
