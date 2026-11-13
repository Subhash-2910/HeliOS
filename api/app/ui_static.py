"""Serve the production UI build (ui/dist) from the API, so the stage runs as one process on :8000.

The build is a single-page app: any path that is not an API route or a real file answers with
index.html and the client-side router takes over. Unknown /api paths keep the JSON error envelope.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from starlette.staticfiles import StaticFiles

from app.errors import ApiError


def mount_ui(app: FastAPI, dist: Path) -> bool:
    """Serve `dist` if it holds a build. Call after every API route is registered."""
    index = dist / "index.html"
    if not index.is_file():
        return False
    root = dist.resolve()
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="ui-assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def ui(path: str) -> FileResponse:
        if path == "api" or path.startswith("api/"):
            raise ApiError(404, "NOT_FOUND", f"no route /{path}")
        candidate = (root / path).resolve()
        if path and candidate.is_file() and root in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index)

    return True
