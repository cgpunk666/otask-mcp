"""Configuration for the oTask MCP client."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from .request_auth import get_request_bearer_token, http_auth_mode


@dataclass(frozen=True, slots=True)
class OtaskConfig:
    """Runtime configuration loaded from environment variables.

    Secret values are marked with ``repr=False`` so accidentally logging this
    object does not expose credentials.
    """

    user: str | None = field(default=None, repr=False)
    password: str | None = field(default=None, repr=False)
    api_token: str | None = field(default=None, repr=False)
    base_url: str = "https://api.otask.ru"
    default_ws_slug: str | None = None
    timeout: float = 30.0
    max_retries: int = 3
    enable_raw_request: bool = False

    @classmethod
    def from_env(cls) -> OtaskConfig:
        """Create config from OTASK_* environment variables.

        This method only reads values. It does not print, log, validate by
        contacting oTask, or otherwise expose credentials.
        """

        timeout_raw = os.getenv("OTASK_TIMEOUT", "30")
        try:
            timeout = float(timeout_raw)
        except ValueError as exc:
            raise ValueError("OTASK_TIMEOUT must be a number") from exc

        request_token = (
            get_request_bearer_token()
            if http_auth_mode() == "pass_through"
            else None
        )
        env_token = os.getenv("OTASK_API_TOKEN") or None
        api_token = request_token or env_token

        user = os.getenv("OTASK_USER") or None
        password = os.getenv("OTASK_PASSWORD") or None
        if request_token:
            user = None
            password = None

        return cls(
            user=user,
            password=password,
            api_token=api_token,
            base_url=(os.getenv("OTASK_BASE_URL") or "https://api.otask.ru").rstrip("/"),
            default_ws_slug=os.getenv("OTASK_DEFAULT_WS_SLUG") or None,
            timeout=timeout,
            enable_raw_request=os.getenv("OTASK_ENABLE_RAW_REQUEST") == "1",
            max_retries=min(max(int(os.getenv("OTASK_MAX_RETRIES", "3")), 0), 10),
        )

    @property
    def has_credentials(self) -> bool:
        """Whether authentication is configured (API token or login credentials)."""

        return bool(self.api_token) or bool(self.user and self.password)

    @property
    def uses_api_token(self) -> bool:
        """Whether requests should authenticate with a preconfigured bearer token."""

        return bool(self.api_token)
