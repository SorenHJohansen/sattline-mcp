"""Project sessions: immutable generations, freshness, locks, and LRU eviction."""

from __future__ import annotations

import asyncio
import logging
import os
import time
from collections import OrderedDict
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

from .config import ProjectConfig, ServerConfig
from .contracts import ProjectView, SessionProvider
from .errors import (
    InputError,
    ProjectUnavailableError,
    SourceDataError,
    StaleGenerationError,
    ToolError,
)
from .freshness import Manifest, manifest_for_roots
from .parser_api import (
    PARSE_FAILURES,
    ProjectIndex,
    ProjectLoadError,
    SattLineProject,
    source_text_for_parse,
)

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class _Generation:
    token: int
    manifest: Manifest
    project: SattLineProject
    loaded: dict[str, tuple[str, str]]
    source_text: dict[str, str] = field(default_factory=dict[str, str])


class ProjectSession:
    """One configured project and its current immutable generation."""

    def __init__(self, config: ProjectConfig, *, next_token: Callable[[], int]) -> None:
        self.config = config
        self.lock = asyncio.Lock()
        self.generation: _Generation | None = None
        self.load_count = 0
        self.last_used = time.monotonic()
        self.references = 0
        self._next_token = next_token

    def _manifest(self) -> Manifest:
        return manifest_for_roots(self.config.roots, self.config.cache_dir)

    def _load(self) -> SattLineProject:
        self.config.cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        return SattLineProject.load(
            self.config.roots,
            self.config.mode,
            self.config.targets,
            cache_dir=self.config.cache_dir,
            validate=self.config.validate,
            strict=self.config.strict,
        )

    def _loaded_files(self, project: SattLineProject) -> dict[str, tuple[str, str]]:
        loaded: dict[str, tuple[str, str]] = {}
        for program in project.programs().values():
            source_path = getattr(program, "source_path", None)
            if source_path is None:
                continue
            actual = str(Path(source_path).resolve())
            loaded[actual] = (program.name, actual)
        return loaded

    def prepare_sync(self) -> None:
        try:
            manifest = self._manifest()
        except ProjectUnavailableError:
            self.generation = None
            raise
        generation = self.generation
        if generation is not None and generation.manifest == manifest:
            return
        # The old generation is unusable as soon as a change is observed.
        self.generation = None
        for attempt in range(3):
            before = manifest if attempt == 0 else self._manifest()
            try:
                project = self._load()
            except ProjectLoadError as exc:
                raise ProjectUnavailableError(f"Project {self.config.name!r} could not be loaded: {exc}") from None
            after = self._manifest()
            if before != after:
                continue
            token = self._next_token()
            self.generation = _Generation(
                token=token,
                manifest=after,
                project=project,
                loaded=self._loaded_files(project),
            )
            self.load_count += 1
            return
        raise ProjectUnavailableError(
            f"Project {self.config.name!r} kept changing while it was loaded. Retry the call."
        )

    async def prepare(self) -> None:
        await asyncio.to_thread(self.prepare_sync)

    def check_unchanged(self, generation: _Generation) -> None:
        if self.generation is not generation:
            raise StaleGenerationError()
        if self._manifest() != generation.manifest:
            raise StaleGenerationError()

    def read_source(self, generation: _Generation, file: str) -> str:
        if self.generation is not generation:
            raise StaleGenerationError()
        canonical = _canonical(file)
        entry = generation.loaded.get(canonical)
        if entry is None:
            raise InputError(
                f"File {file!r} is not a loaded source in project {self.config.name!r}. "
                "Pass an absolute path returned by a tool."
            )
        cached = generation.source_text.get(canonical)
        if cached is not None:
            return cached
        _, actual = entry
        try:
            text = source_text_for_parse(Path(actual))
        except PARSE_FAILURES as exc:
            raise SourceDataError(f"Could not read source {actual}: {exc}") from None
        # The read can race with an editor. Never pair newer text with an old
        # generation's locations.
        self.check_unchanged(generation)
        generation.source_text[canonical] = text
        return text


class GenerationView:
    """One generation exposed through the tool-facing contract."""

    def __init__(self, session: ProjectSession, generation: _Generation) -> None:
        self._session = session
        self._generation = generation

    @property
    def name(self) -> str:
        return self._session.config.name

    @property
    def generation_id(self) -> int:
        return self._generation.token

    @property
    def project(self) -> SattLineProject:
        return self._generation.project

    @property
    def index(self) -> ProjectIndex:
        return self._generation.project.index

    def _program_source(self, program_name: str) -> tuple[str, str]:
        try:
            program = self._generation.project.get(program_name)
        except KeyError:
            raise InputError(f"Program {program_name!r} is not loaded in project {self.name!r}.") from None
        source_path = getattr(program, "source_path", None)
        if source_path is None:
            raise InputError(f"Program {program_name!r} has no loaded source file.")
        actual = str(Path(source_path).resolve())
        return actual, program.name

    def source_path_for_program(self, program: str) -> str:
        actual, _ = self._program_source(program)
        return actual

    def source_path_for_unit(self, unit: str) -> str:
        return self.source_path_for_program(unit)

    def resolve_loaded_file(self, file: str) -> str:
        canonical = _canonical(file)
        entry = self._generation.loaded.get(canonical)
        if entry is None:
            raise InputError(
                f"File {file!r} is not a loaded source in project {self.name!r}. "
                "Pass an absolute path returned by a tool."
            )
        return entry[1]

    def parser_file_key(self, file: str) -> str:
        canonical = _canonical(file)
        entry = self._generation.loaded.get(canonical)
        if entry is None:
            raise InputError(f"File {file!r} is not a loaded source in project {self.name!r}.")
        return entry[0]

    def read_source(self, file: str) -> str:
        return self._session.read_source(self._generation, file)


def _canonical(file: str) -> str:
    path = Path(os.path.expanduser(file))
    if not path.is_absolute():
        raise InputError("File paths must be absolute paths returned by a tool.")
    try:
        return str(path.resolve())
    except OSError:
        return os.path.abspath(str(path))


class SessionManager(SessionProvider):
    """Lifetime and concurrency owner for configured project sessions."""

    def __init__(self, config: ServerConfig) -> None:
        self.config = config
        self._sessions: OrderedDict[str, ProjectSession] = OrderedDict()
        self._lock = asyncio.Lock()
        self._token = 0

    @property
    def default_project(self) -> str:
        return self.config.default_project

    def names(self) -> tuple[str, ...]:
        return tuple(self.config.projects)

    def _next_token(self) -> int:
        self._token += 1
        return self._token

    def _resolve_name(self, project: str | None) -> str:
        name = self.default_project if project is None else project
        if name not in self.config.projects:
            configured = ", ".join(self.names())
            raise InputError(
                f"Unknown project {name!r}. Configured projects: {configured}. "
                f"The default is {self.default_project!r}; omit project to use it."
            )
        return name

    def _trim_locked(self, now: float, *, keep: str | None = None) -> None:
        idle = self.config.idle_seconds
        if idle > 0:
            for name, session in list(self._sessions.items()):
                if name == keep or session.references > 0:
                    continue
                if now - session.last_used >= idle:
                    del self._sessions[name]
        while len(self._sessions) > self.config.max_sessions:
            candidates = [
                (session.last_used, name)
                for name, session in self._sessions.items()
                if session.references == 0 and name != keep
            ]
            if not candidates:
                return
            _, victim = min(candidates)
            del self._sessions[victim]

    @asynccontextmanager
    async def use(self, project: str | None) -> AsyncGenerator[ProjectView]:
        name = self._resolve_name(project)
        now = time.monotonic()
        async with self._lock:
            self._trim_locked(now)
            session = self._sessions.get(name)
            if session is None:
                session = ProjectSession(self.config.projects[name], next_token=self._next_token)
                self._sessions[name] = session
            self._sessions.move_to_end(name)
            session.references += 1
            session.last_used = now
        try:
            async with session.lock:
                await session.prepare()
                generation = session.generation
                if generation is None:  # pragma: no cover - prepare raises or installs one
                    raise ProjectUnavailableError(f"Project {name!r} has no loaded generation.")
                view = GenerationView(session, generation)
                try:
                    yield view
                except StaleGenerationError:
                    if session.generation is generation:
                        session.generation = None
                    raise
        finally:
            async with self._lock:
                session.references = max(0, session.references - 1)
                session.last_used = time.monotonic()
                self._trim_locked(session.last_used)

    async def prewarm(self, project: str | None = None) -> None:
        try:
            async with self.use(project):
                return
        except ToolError as exc:
            _LOGGER.warning("Prewarm failed for %s: %s", project or self.default_project, exc.message)
        except Exception:
            _LOGGER.exception("Unexpected prewarm failure for %s", project or self.default_project)
