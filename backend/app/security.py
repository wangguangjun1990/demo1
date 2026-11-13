import base64
import hashlib
import hmac
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

SENSITIVE_KEYS = {"api_key", "apikey", "authorization", "key", "token", "secret"}
SECRET_PATTERN = re.compile(r"(?i)(api[_-]?key|authorization|token|secret)([=:\s]+)([^\s,&]+)")


class AuthenticationError(PermissionError):
    pass


@dataclass(frozen=True)
class Principal:
    subject: str
    authenticated: bool


class PrincipalAuthenticator:
    def __init__(self, demo_mode: bool, secret: str | None) -> None:
        self._demo_mode = demo_mode
        self._secret = secret

    def resolve(self, authorization: str | None) -> Principal:
        if self._demo_mode and not authorization:
            return Principal(subject="local-demo", authenticated=False)
        if self._secret is None:
            raise AuthenticationError("authentication is not configured")
        if not authorization or not authorization.startswith("Bearer "):
            raise AuthenticationError("bearer token is required")
        token = authorization.removeprefix("Bearer ").strip()
        try:
            payload_part, signature_part = token.split(".", maxsplit=1)
            expected = hmac.new(
                self._secret.encode(), payload_part.encode(), hashlib.sha256
            ).digest()
            signature = _base64url_decode(signature_part)
            if not hmac.compare_digest(signature, expected):
                raise AuthenticationError("invalid bearer token")
            payload = json.loads(_base64url_decode(payload_part))
            subject = payload["sub"]
            expires_at = int(payload["exp"])
        except AuthenticationError:
            raise
        except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise AuthenticationError("invalid bearer token") from exc
        if not isinstance(subject, str) or not subject or len(subject) > 160:
            raise AuthenticationError("invalid bearer token subject")
        if expires_at <= int(datetime.now(UTC).timestamp()):
            raise AuthenticationError("bearer token has expired")
        return Principal(subject=subject, authenticated=True)


def issue_bearer_token(subject: str, expires_at: datetime, secret: str) -> str:
    if not subject or expires_at.tzinfo is None:
        raise ValueError("subject and timezone-aware expiry are required")
    payload = json.dumps(
        {"sub": subject, "exp": int(expires_at.timestamp())},
        separators=(",", ":"),
        sort_keys=True,
    ).encode()
    payload_part = _base64url_encode(payload)
    signature = hmac.new(secret.encode(), payload_part.encode(), hashlib.sha256).digest()
    return f"{payload_part}.{_base64url_encode(signature)}"


def _base64url_encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def _base64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def redact_url(value: str) -> str:
    try:
        parts = urlsplit(value)
    except ValueError:
        return "[REDACTED_URL]"
    if not parts.scheme or not parts.netloc:
        return SECRET_PATTERN.sub(r"\1\2[REDACTED]", value)
    query = [
        (key, "[REDACTED]" if key.lower() in SENSITIVE_KEYS else item)
        for key, item in parse_qsl(parts.query, keep_blank_values=True)
    ]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def redact(value: Any) -> Any:
    if isinstance(value, str):
        return redact_url(value) if "://" in value else SECRET_PATTERN.sub(r"\1\2[REDACTED]", value)
    if isinstance(value, Mapping):
        return {
            str(key): "[REDACTED]" if str(key).lower() in SENSITIVE_KEYS else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value
