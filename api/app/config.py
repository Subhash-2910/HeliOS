"""Settings, read once from the environment and the repo-root .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv() -> None:
    path = REPO_ROOT / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()


@dataclass(frozen=True)
class Settings:
    agent_mode: str = os.environ.get("HELIOS_AGENT_MODE", "replay")
    dev: bool = os.environ.get("HELIOS_DEV", "0") == "1"
    pg_ro_dsn: str = os.environ.get(
        "HELIOS_PG_RO_DSN", "postgresql://helios_ro:helios_ro@localhost:5433/helios_demo")
    # helios_exec DSN is deliberately NOT exposed here. Only app.eye.dryrun and
    # app.executor read HELIOS_PG_EXEC_DSN themselves (CLAUDE.md "Never do").
    data_dir: Path = REPO_ROOT / "data"
    app_db_path: Path = REPO_ROOT / "data" / "helios.sqlite"
    ui_origin: str = os.environ.get("HELIOS_UI_ORIGIN", "http://localhost:5173")


settings = Settings()
