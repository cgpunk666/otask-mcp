"""OpenTelemetry tracing helpers for oTask MCP.

Provides tracer initialization and span helpers for instrumenting
``_do_request`` and batch operations.  OTel is **always safe**:
when no exporter is configured it is a no-op with negligible overhead.

Usage::

    pip install otask-mcp[tracing]              # one-time install
    export OTEL_EXPORTER_OTLP_ENDPOINT=http://jaeger:4318
    export OTEL_SERVICE_NAME=otask-mcp          # optional

Then call ``init_tracing()`` once during bootstrap — spans are
auto-created in ``_do_request`` and ``otask_call_batch``.

"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

# Guard: OTel packages are optional. When missing the module still
# imports but every helper becomes a no-op.
try:
    from opentelemetry import trace  # type: ignore[import-untyped]
    from opentelemetry.sdk.trace import TracerProvider  # type: ignore[import-untyped]
    from opentelemetry.sdk.trace.export import (  # type: ignore[import-untyped]
        BatchSpanProcessor,
        ConsoleSpanExporter,
    )

    _HAS_OTEL = True
except ImportError:
    _HAS_OTEL = False

_TRACER_NAME = "otask_mcp"
_tracer: Any = None


def _noop_tracer() -> Any:
    """Return a minimal no-op object that acts like a tracer."""

    @contextmanager
    def _noop_span(*args: Any, **kwargs: Any) -> Iterator[Any]:
        class _NoopSpan:
            def set_attribute(self, *a: Any, **kw: Any) -> None: ...
            def set_status(self, *a: Any, **kw: Any) -> None: ...
            def record_exception(self, *a: Any, **kw: Any) -> None: ...
            def add_event(self, *a: Any, **kw: Any) -> None: ...
        yield _NoopSpan()

    return type("_NoopTracer", (), {
        "start_as_current_span": staticmethod(
            lambda name, **kw: _noop_span()
        ),
    })()


# ── public API ──────────────────────────────────────────────────────────


def init_tracing() -> None:
    """Set up the OTel tracer provider. No-op when OTel is not installed
    or ``OTEL_EXPORTER_OTLP_ENDPOINT`` is not set.

    Called once during ``bootstrap_mcp_server()``.
    """
    global _tracer

    if not _HAS_OTEL:
        _tracer = _noop_tracer()
        return

    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()

    if endpoint:
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (  # type: ignore[import-untyped]
                OTLPSpanExporter,
            )

            provider = TracerProvider()
            provider.add_span_processor(
                BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint))
            )
            trace.set_tracer_provider(provider)
        except Exception:
            pass  # exporter setup failed — fall through to console

    if os.getenv("OTEL_TRACES_CONSOLE", "").strip().lower() in ("1", "true"):
        provider = trace.get_tracer_provider() or TracerProvider()
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
        trace.set_tracer_provider(provider)

    _tracer = trace.get_tracer(_TRACER_NAME)


def get_tracer() -> Any:
    """Return the configured tracer (or a no-op fallback)."""
    global _tracer
    if _tracer is None:
        _tracer = _noop_tracer()
    return _tracer
