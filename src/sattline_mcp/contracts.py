"""Interfaces between tool modules and live project sessions."""

from __future__ import annotations

from contextlib import AbstractAsyncContextManager
from typing import Protocol

from .parser_api import ProjectIndex, SattLineProject


class ProjectView(Protocol):
    """One generation-bound, read-only view of a loaded project."""

    @property
    def name(self) -> str: ...

    @property
    def generation_id(self) -> int: ...

    @property
    def project(self) -> SattLineProject: ...

    @property
    def index(self) -> ProjectIndex: ...

    def source_path_for_program(self, program: str) -> str: ...

    def source_path_for_unit(self, unit: str) -> str: ...

    def resolve_loaded_file(self, file: str) -> str: ...

    def parser_file_key(self, file: str) -> str: ...

    def read_source(self, file: str) -> str: ...


class SessionProvider(Protocol):
    """Acquire one serialized project operation and its current view."""

    def use(self, project: str | None) -> AbstractAsyncContextManager[ProjectView]: ...

    def names(self) -> tuple[str, ...]: ...

    @property
    def default_project(self) -> str: ...


class ToolContext(Protocol):
    """The environment a tool handler receives."""

    @property
    def sessions(self) -> SessionProvider: ...
