from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_license_exists_and_is_mit() -> None:
    license_path = ROOT / "LICENSE"
    assert license_path.is_file(), "LICENSE must exist at repo root"
    text = license_path.read_text(encoding="utf-8")
    assert "MIT License" in text


def test_dockerfiles_define_expected_services_and_ports() -> None:
    backend_df = ROOT / "backend" / "Dockerfile"
    frontend_df = ROOT / "frontend" / "Dockerfile"
    assert backend_df.is_file(), "backend/Dockerfile must exist"
    assert frontend_df.is_file(), "frontend/Dockerfile must exist"

    backend_text = backend_df.read_text(encoding="utf-8")
    assert "EXPOSE 8000" in backend_text
    assert "uvicorn" in backend_text
    assert "app.main:app" in backend_text
    assert "/health" in backend_text

    frontend_text = frontend_df.read_text(encoding="utf-8")
    assert "EXPOSE 5174" in frontend_text
    assert "5174" in frontend_text
    assert "npm" in frontend_text


def test_docker_compose_and_dockerignore() -> None:
    compose_path = ROOT / "docker-compose.yml"
    dockerignore_path = ROOT / ".dockerignore"
    assert compose_path.is_file(), "docker-compose.yml must exist"
    assert dockerignore_path.is_file(), ".dockerignore must exist"

    compose_text = compose_path.read_text(encoding="utf-8")
    assert "backend:" in compose_text
    assert "frontend:" in compose_text
    assert re.search(r"8000\}:8000", compose_text)
    assert re.search(r"5174\}:5174", compose_text)
    assert "PITWALL_BACKEND" in compose_text
    assert "http://backend:8000" in compose_text

    ignore_text = dockerignore_path.read_text(encoding="utf-8")
    for pattern in (".venv/", "frontend/node_modules/", ".env", ".ideaforge/"):
        assert pattern in ignore_text
