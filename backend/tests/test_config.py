from pathlib import Path

import pytest

from app.config import Settings
from app.services import build_services


def test_allowed_origins_accepts_comma_separated_environment_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "ALLOWED_ORIGINS",
        "http://localhost:5173, http://127.0.0.1:5173",
    )

    settings = Settings(_env_file=None)

    assert settings.allowed_origins == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]


def test_openai_responses_endpoint_is_normalized_to_sdk_base_url() -> None:
    settings = Settings(
        _env_file=None,
        openai_base_url="https://token.iol8.net/v1/responses\u00a0",
    )

    assert settings.openai_base_url == "https://token.iol8.net/v1"


def test_agent_orchestrator_defaults_to_langgraph_and_supports_legacy_fallback() -> None:
    assert Settings(_env_file=None).agent_orchestrator == "langgraph"
    assert Settings(_env_file=None, agent_orchestrator="legacy").agent_orchestrator == "legacy"


def test_production_runtime_requires_authentication_secret() -> None:
    settings = Settings(
        _env_file=None,
        demo_mode=False,
        openai_api_key="openai-test",
        amap_maps_api_key="amap-test",
    )
    assert "AUTH_TOKEN_SECRET is required outside demo mode" in settings.validate_runtime()


async def test_service_startup_fails_closed_for_invalid_runtime_configuration(
    tmp_path: Path,
) -> None:
    settings = Settings(
        _env_file=None,
        demo_mode=False,
        openai_api_key="openai-test",
        amap_maps_api_key="amap-test",
        preference_db_path=tmp_path / "preferences.db",
        runtime_db_path=tmp_path / "runtime.db",
    )
    with pytest.raises(RuntimeError, match="AUTH_TOKEN_SECRET"):
        await build_services(settings, tmp_path)
