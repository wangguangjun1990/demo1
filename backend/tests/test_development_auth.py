from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
from app.config import Settings
from app.security import PrincipalAuthenticator

AUTH_SECRET = "development-auth-secret-with-at-least-32-bytes"


def settings(tmp_path: Path, *, app_env: str = "development", demo_mode: bool = False) -> Settings:
    return Settings(
        _env_file=None,
        app_env=app_env,
        demo_mode=demo_mode,
        openai_api_key="test-openai-key",
        amap_maps_api_key="test-amap-key",
        auth_token_secret=AUTH_SECRET,
        preference_db_path=tmp_path / "preferences.db",
        runtime_db_path=tmp_path / "runtime.db",
    )


def test_development_session_issues_a_valid_local_token(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main_module, "build_services", AsyncMock(return_value=object()))

    with TestClient(main_module.create_app(settings(tmp_path))) as client:
        response = client.post("/api/auth/development-session")

    assert response.status_code == 200
    payload = response.json()
    assert payload["token_type"] == "bearer"
    principal = PrincipalAuthenticator(demo_mode=False, secret=AUTH_SECRET).resolve(
        f"Bearer {payload['access_token']}"
    )
    assert principal.subject == main_module.DEVELOPMENT_SESSION_SUBJECT
    assert principal.authenticated is True


def test_development_session_is_unavailable_outside_real_development_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(main_module, "build_services", AsyncMock(return_value=object()))

    for app_env, demo_mode in (("production", False), ("development", True)):
        with TestClient(
            main_module.create_app(settings(tmp_path, app_env=app_env, demo_mode=demo_mode))
        ) as client:
            response = client.post("/api/auth/development-session")
        assert response.status_code == 404
