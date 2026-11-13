from datetime import UTC, datetime, timedelta

import pytest

from app.security import (
    AuthenticationError,
    PrincipalAuthenticator,
    issue_bearer_token,
    redact,
    redact_url,
)


def test_redacts_url_key_and_nested_secrets() -> None:
    assert "secret-value" not in redact_url("https://mcp.amap.com/mcp?key=secret-value&mode=test")
    payload = redact({"api_key": "secret-value", "nested": {"token": "token-value"}})
    assert payload == {"api_key": "[REDACTED]", "nested": {"token": "[REDACTED]"}}


def test_demo_authenticator_uses_explicit_local_principal() -> None:
    principal = PrincipalAuthenticator(demo_mode=True, secret=None).resolve(None)
    assert principal.subject == "local-demo"
    assert principal.authenticated is False


def test_production_authenticator_validates_signature_subject_and_expiry() -> None:
    secret = "test-secret-with-enough-entropy"
    token = issue_bearer_token(
        "user-123",
        datetime.now(UTC) + timedelta(minutes=5),
        secret,
    )
    principal = PrincipalAuthenticator(demo_mode=False, secret=secret).resolve(f"Bearer {token}")
    assert principal.subject == "user-123"
    assert principal.authenticated is True

    with pytest.raises(AuthenticationError):
        PrincipalAuthenticator(demo_mode=False, secret="different").resolve(f"Bearer {token}")

    expired = issue_bearer_token(
        "user-123",
        datetime.now(UTC) - timedelta(seconds=1),
        secret,
    )
    with pytest.raises(AuthenticationError, match="expired"):
        PrincipalAuthenticator(demo_mode=False, secret=secret).resolve(f"Bearer {expired}")


def test_production_authenticator_rejects_missing_token() -> None:
    with pytest.raises(AuthenticationError, match="required"):
        PrincipalAuthenticator(demo_mode=False, secret="secret").resolve(None)
