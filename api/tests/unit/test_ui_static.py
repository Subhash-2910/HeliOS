"""Serving the production UI build from the API (the stage runs as one process on :8000)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import errors
from app.ui_static import mount_ui


@pytest.fixture
def dist(tmp_path: Path) -> Path:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>helios</html>", encoding="utf-8")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path.parent / "secret.txt").write_text("not for the browser", encoding="utf-8")
    return tmp_path


@pytest.fixture
def client(dist: Path) -> TestClient:
    app = FastAPI()
    errors.install(app)

    @app.get("/api/health")
    def health() -> dict[str, bool]:
        return {"ok": True}

    assert mount_ui(app, dist)
    return TestClient(app)


def test_root_and_client_routes_get_index(client):
    for path in ("/", "/agent", "/audit/anything"):
        r = client.get(path)
        assert r.status_code == 200 and "helios" in r.text, path


def test_assets_and_files_are_served(client):
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/favicon.svg").text == "<svg/>"


def test_api_routes_still_win(client):
    assert client.get("/api/health").json() == {"ok": True}


def test_unknown_api_path_keeps_the_error_envelope(client):
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.json()["error"]["code"] == "NOT_FOUND"


def test_paths_outside_the_build_are_not_served(client):
    for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt"):
        assert "not for the browser" not in client.get(path).text, path


def test_nothing_is_mounted_without_a_build(tmp_path):
    app = FastAPI()
    assert mount_ui(app, tmp_path / "missing") is False
    assert TestClient(app).get("/").status_code == 404
