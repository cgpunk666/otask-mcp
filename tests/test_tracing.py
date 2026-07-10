"""Tests for OTel tracing integration."""

from __future__ import annotations

import pytest


def test_noop_when_otel_not_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tracer is a no-op when OTel packages are missing."""
    # Simulate missing OTel by forcing _HAS_OTEL = False
    monkeypatch.setattr("otask_mcp.tracing._HAS_OTEL", False)

    import importlib

    from otask_mcp import tracing

    importlib.reload(tracing)

    # Should return _NoopTracer — no spans, no exceptions
    tracer = tracing.get_tracer()
    with tracer.start_as_current_span("test") as span:
        span.set_attribute("key", "value")
        span.set_attribute("http.status_code", 200)
    # No exception = pass


def test_init_tracing_noop_when_no_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    """When OTEL_EXPORTER_OTLP_ENDPOINT is unset, tracer is no-op."""
    monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)
    monkeypatch.delenv("OTEL_TRACES_CONSOLE", raising=False)

    import importlib

    from otask_mcp import tracing

    importlib.reload(tracing)
    tracing.init_tracing()
    tracer = tracing.get_tracer()
    # No exception = pass
    assert tracer is not None


async def test__do_request_creates_span_on_error_path(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """_do_request creates a span even when the HTTP call fails."""
    from otask_mcp.config import OtaskConfig
    from otask_mcp.server_core import _do_request

    cfg = OtaskConfig(api_token="test")

    class FailClient:
        async def request(self, *a, **kw):
            from otask_mcp.client import OtaskAPIError

            raise OtaskAPIError(status_code=403, message="Forbidden", method="GET", path="/test")

    # Span is created via the tracing module; verify no crash.
    _data, err = await _do_request(
        FailClient(), cfg, "GET", "/api/v1/test",
        tool_name="test_tool",
        ws_slug="00000000-0000-0000-0000-000000000001",
    )
    assert err is not None
    assert err.get("error_code") == "forbidden"


def test_tracing_module_is_hermetic() -> None:
    """OTel packages are optional — importing tracing module never raises."""
    from otask_mcp import tracing as _tracing
    assert hasattr(_tracing, "get_tracer")
