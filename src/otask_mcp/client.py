"""HTTP client for the oTask API with lazy bearer authentication."""

from __future__ import annotations

import asyncio
import random
from typing import Any

import httpx

from .config import OtaskConfig


class OtaskAPIError(Exception):
    """Normalized oTask API error safe to return from MCP tools."""

    def __init__(
        self,
        *,
        status_code: int | None,
        method: str,
        path: str,
        body: Any = None,
        message: str | None = None,
    ) -> None:
        self.status_code = status_code
        self.method = method.upper()
        self.path = path
        self.body = _summarize_body(body)
        self.message = message or "oTask API request failed"
        super().__init__(self.message)

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable representation of the error."""

        return {
            "ok": False,
            "error": self.message,
            "status_code": self.status_code,
            "method": self.method,
            "path": self.path,
            "body": self.body,
        }


_SENSITIVE_BODY_KEYS = {
    "access_token",
    "api_key",
    "authorization",
    "bearer",
    "key",
    "password",
    "refresh_token",
    "secret",
    "token",
}


def _summarize_body(body: Any) -> Any:
    """Keep response body summaries JSON-serializable, bounded, and redacted."""

    if body is None:
        return None
    if isinstance(body, (str, int, float, bool)):
        text = str(body)
        return text if len(text) <= 500 else text[:497] + "..."
    if isinstance(body, list):
        return [_summarize_body(item) for item in body[:20]]
    if isinstance(body, dict):
        summarized: dict[str, Any] = {}
        for key, value in list(body.items())[:50]:
            key_text = str(key)
            if key_text.lower() in _SENSITIVE_BODY_KEYS:
                summarized[key_text] = "[REDACTED]"
            else:
                summarized[key_text] = _summarize_body(value)
        return summarized
    return str(body)


def _response_body(response: httpx.Response) -> Any:
    if not response.content:
        return None
    try:
        return response.json()
    except ValueError:
        return response.text


class OtaskClient:
    """Small async oTask API client.

    Authentication modes:

    * **API token** — when ``OTASK_API_TOKEN`` is set, the client sends
      ``Authorization: Bearer <token>`` and never calls ``/api/v1/auth/login``
      unless a 401 retry falls back to login credentials (see below).
    * **Login** — when only ``OTASK_USER`` / ``OTASK_PASSWORD`` are set, the
      bearer token is obtained via login and cached in memory.

    Rate limiting (HTTP 429):
        The client retries rate-limited requests up to 3 times with
        exponential backoff (2^n seconds) plus random jitter (0-1000 ms
        added per retry). This applies to **all** endpoints including
        ``/api/v1/auth/login``.  If all 3 retries are exhausted the 429
        response is raised as an ``OtaskAPIError``.

    **401 handling:** on an authenticated request that returns HTTP 401, the
    in-memory token is cleared and the original request is retried once. If
    ``OTASK_USER`` and ``OTASK_PASSWORD`` are configured, the client attempts
    a fresh login before retrying. If only ``OTASK_API_TOKEN`` is configured
    (no login credentials), the client raises ``OtaskAPIError`` with a clear
    message instead of retrying — the static token must be refreshed manually.

    .. hint::

       **Client reuse matters for rate limits.**  Each ``OtaskClient``
       instance performs its own login and maintains its own in-memory token.
       Creating many short-lived clients triggers repeated ``POST
       /api/v1/auth/login`` calls, each counting toward the 20 req/min rate
       limit on the auth endpoint.  Always share a single client instance
       across requests (see :func:`otask_mcp.server._get_client`).
    """

    def __init__(
        self,
        config: OtaskConfig | None = None,
        *,
        http_client: httpx.AsyncClient | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.config = config or OtaskConfig.from_env()
        self._token: str | None = self.config.api_token
        self._refresh_token: str | None = None
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            base_url=self.config.base_url,
            timeout=self.config.timeout,
            transport=transport,
        )

    @property
    def token(self) -> str | None:
        """Current in-memory bearer token, primarily for tests/status checks."""

        return self._token

    async def aclose(self) -> None:
        """Close the underlying HTTP client if this instance created it."""

        if self._owns_client:
            await self._client.aclose()

    async def close(self) -> None:
        """Alias for :meth:`aclose` (lifespan / test cleanup)."""

        await self.aclose()

    async def __aenter__(self) -> OtaskClient:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    async def login(self) -> dict[str, Any]:
        """Authenticate with oTask and store the bearer token in memory."""

        if not self.config.user or not self.config.password:
            raise OtaskAPIError(
                status_code=None,
                method="POST",
                path="/api/v1/auth/login",
                message="OTASK_API_TOKEN or OTASK_USER and OTASK_PASSWORD are required for authenticated requests",
            )

        path = "/api/v1/auth/login"
        return await self._login_with_retry(path, retries=0)

    async def _login_with_retry(self, path: str, retries: int) -> dict[str, Any]:
        """POST to auth/login with 429 retry + jitter (max 3 retries)."""

        try:
            response = await self._client.post(
                path,
                json={
                    "email": self.config.user,
                    "password": self.config.password,
                },
            )
        except httpx.HTTPError as exc:
            raise OtaskAPIError(
                status_code=None,
                method="POST",
                path=path,
                message=str(exc),
            ) from exc

        body = _response_body(response)

        # Retry 429 rate-limit with exponential backoff + jitter
        if response.status_code == 429 and retries < 3:
            backoff = 1.0 * (2**retries) * (0.5 + random.random())
            await asyncio.sleep(min(backoff, 30.0))
            return await self._login_with_retry(path, retries=retries + 1)

        if response.status_code >= 400:
            raise OtaskAPIError(
                status_code=response.status_code,
                method="POST",
                path=path,
                body=body,
            )
        if not isinstance(body, dict):
            raise OtaskAPIError(
                status_code=response.status_code,
                method="POST",
                path=path,
                body=body,
                message="oTask login response was not a JSON object",
            )

        token = body.get("token") or body.get("access_token")
        if not isinstance(token, str) or not token:
            raise OtaskAPIError(
                status_code=response.status_code,
                method="POST",
                path=path,
                body=body,
                message="oTask login response did not include a token",
            )

        self._token = token
        refresh_token = body.get("refresh_token")
        self._refresh_token = refresh_token if isinstance(refresh_token, str) else None
        return body

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: Any = None,
        data: Any = None,
        files: Any = None,
        auth: bool = True,
    ) -> Any:
        """Send an oTask API request and return a JSON-serializable result."""

        return await self._request(
            method,
            path,
            params=params,
            json=json,
            data=data,
            files=files,
            auth=auth,
            retried=False,
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None,
        json: Any,
        data: Any,
        files: Any,
        auth: bool,
        retried: bool,
        _429_retries: int = 0,
        _transient_retries: int = 0,
    ) -> Any:
        method_upper = method.upper()
        headers: dict[str, str] = {}
        if auth:
            if not self._token:
                if self.config.api_token:
                    self._token = self.config.api_token
                else:
                    await self.login()
            headers["Authorization"] = f"Bearer {self._token}"

        try:
            response = await self._client.request(
                method_upper,
                path,
                params=params,
                json=json,
                data=data,
                files=files,
                headers=headers,
            )
        except (httpx.ConnectError, httpx.ReadTimeout, httpx.ConnectTimeout) as exc:
            if _transient_retries < self.config.max_retries:
                backoff = 1.0 * (2**_transient_retries) * (0.5 + random.random())
                await asyncio.sleep(min(backoff, 30.0))
                return await self._request(
                    method_upper,
                    path,
                    params=params,
                    json=json,
                    data=data,
                    files=files,
                    auth=auth,
                    retried=retried,
                    _429_retries=_429_retries,
                    _transient_retries=_transient_retries + 1,
                )
            raise OtaskAPIError(
                status_code=None,
                method=method_upper,
                path=path,
                message=str(exc),
            ) from exc
        except httpx.HTTPError as exc:
            raise OtaskAPIError(
                status_code=None,
                method=method_upper,
                path=path,
                message=str(exc),
            ) from exc

        body = _response_body(response)

        # Retry 429 rate-limit with exponential backoff + jitter (max 3 retries)
        if response.status_code == 429 and _429_retries < 3:
            backoff = 1.0 * (2**_429_retries) * (0.5 + random.random())  # jittered: ~0.5-1.5s, ~1-3s, ~2-6s
            await asyncio.sleep(min(backoff, 30.0))
            return await self._request(
                method_upper,
                path,
                params=params,
                json=json,
                data=data,
                files=files,
                auth=auth,
                retried=retried,
                _429_retries=_429_retries + 1,
                _transient_retries=_transient_retries,
            )

        # Retry 5xx on idempotent methods
        if (
            response.status_code >= 500
            and method_upper in ("GET", "HEAD")
            and _transient_retries < self.config.max_retries
        ):
            backoff = 1.0 * (2**_transient_retries) * (0.5 + random.random())
            await asyncio.sleep(min(backoff, 30.0))
            return await self._request(
                method_upper,
                path,
                params=params,
                json=json,
                data=data,
                files=files,
                auth=auth,
                retried=retried,
                _429_retries=_429_retries,
                _transient_retries=_transient_retries + 1,
            )

        if auth and response.status_code == 401 and not retried:
            self._token = None
            if self.config.user and self.config.password:
                await self.login()
                return await self._request(
                    method_upper,
                    path,
                    params=params,
                    json=json,
                    data=data,
                    files=files,
                    auth=auth,
                    retried=True,
                    _transient_retries=_transient_retries,
                )
            raise OtaskAPIError(
                status_code=401,
                method=method_upper,
                path=path,
                body=body,
                message=(
                    "OTASK_API_TOKEN was rejected (401); update the token or set "
                    "OTASK_USER and OTASK_PASSWORD for automatic re-login"
                ),
            )

        if response.status_code >= 400:
            raise OtaskAPIError(
                status_code=response.status_code,
                method=method_upper,
                path=path,
                body=body,
            )
        return body
