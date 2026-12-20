"""Server instructions derived from the active configuration."""

from __future__ import annotations

from .config import ServerConfig


def build_instructions(config: ServerConfig) -> str:
    names = ", ".join(config.projects)
    default = config.default_project
    return (
        "SattLine MCP provides read-only navigation of loaded SattLine projects. "
        f"Configured projects: {names}. Default project: {default}. "
        "Pass project to choose another; omit it for the default.\n\n"
        "Workflow:\n"
        "1. Use locate for a known identifier, suffix, source position, or module selector. "
        "Use search for a structural AST pattern; natural-language descriptions are not exact lookups. "
        "search with catalog=true lists node kinds and allowed fields.\n"
        "2. Open returned locations with show_source and navigate directly to the returned path and line. "
        "Do not search again for code already returned in this conversation unless the session reports a change.\n"
        "3. Use related after finding a declaration or module, facts for a parser fact family, "
        "contract for a module definition or instance, and review for a structural source overview. "
        "review is not lint findings or change review.\n"
        "4. A truncation note means more rows exist. Raise limit within its cap, narrow the selector, "
        "or page with a different line window.\n"
        "5. All paths in results are absolute and only loaded project sources can be opened. "
        "The server checks project freshness before each call and rebuilds invalidated sessions."
    )
