"""Domain failures and their agent-facing wording."""

from __future__ import annotations


class ToolError(Exception):
    """A failure reported to the MCP client as a tool error."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InputError(ToolError):
    """A tool argument is malformed or cannot select anything in this project."""


class ProjectUnavailableError(ToolError):
    """A configured project could not be loaded from its current files."""


class SourceDataError(ToolError):
    """A loaded source file could not be read as source text."""


class StaleGenerationError(ToolError):
    """Files changed while a generation-bound answer was being prepared."""

    def __init__(self, message: str = "Project files changed during the query. Retry the call.") -> None:
        super().__init__(message)


class ConfigError(ValueError):
    """The server configuration is absent or invalid."""
