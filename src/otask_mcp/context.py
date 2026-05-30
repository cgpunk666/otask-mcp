"""Runtime tool context for oTask MCP tool registration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from types import ModuleType

from .client import OtaskClient
from .config import OtaskConfig


@dataclass(frozen=True, slots=True)
class ToolContext:
    """Runtime dependencies resolved at call time (config + shared client)."""

    config_factory: Callable[[], OtaskConfig]
    get_client: Callable[[OtaskConfig | None], OtaskClient]


def build_tool_context(*, runtime_module: ModuleType) -> ToolContext:
    """Build a context whose factories delegate to *runtime_module* on each call.

    Delegating through *runtime_module* preserves test monkeypatching on
    ``otask_mcp.server`` (_config_factory, _get_client, _client_factory).
    """

    def config_factory() -> OtaskConfig:
        return runtime_module._config_factory()

    def get_client(config: OtaskConfig | None = None) -> OtaskClient:
        return runtime_module._get_client(config)

    return ToolContext(config_factory=config_factory, get_client=get_client)
