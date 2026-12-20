"""Tool specifications and registration."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass

from .contracts import ToolContext

Handler = Callable[[Mapping[str, object], ToolContext], Awaitable[str]]


@dataclass(frozen=True, slots=True)
class ToolSpec:
    name: str
    title: str
    description: str
    input_schema: dict[str, object]
    handler: Handler


def object_schema(
    properties: dict[str, object],
    *,
    required: tuple[str, ...] = (),
) -> dict[str, object]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(required),
        "additionalProperties": False,
    }


def all_tools() -> tuple[ToolSpec, ...]:
    from .tools import contract, facts, locate, related, review, search, show_source

    return (
        locate.TOOL,
        show_source.TOOL,
        related.TOOL,
        search.TOOL,
        facts.TOOL,
        contract.TOOL,
        review.TOOL,
    )
