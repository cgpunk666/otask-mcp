"""Shared ToolAnnotations helper for tool modules."""

from mcp.types import ToolAnnotations as _TA


def _ann(ro: bool = False, de: bool = False, idi: bool = False, ow: bool = True) -> _TA:
    """Build a ToolAnnotations instance from compact keyword arguments."""
    return _TA(
        readOnlyHint=ro, destructiveHint=de, idempotentHint=idi, openWorldHint=ow
    )
