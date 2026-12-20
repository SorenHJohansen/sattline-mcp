"""review: compact structural overview with exact original source slices."""

from __future__ import annotations

import asyncio
import hashlib
import threading
from collections import OrderedDict
from collections.abc import Mapping
from typing import cast

from ..contracts import ProjectView, ToolContext
from ..errors import InputError, SourceDataError
from ..parser_api import (
    PARSE_FAILURES,
    ReviewDocument,
    ReviewFilterError,
    ReviewRow,
    review_source_text,
)
from ..render import clip_cell, inline_source, limit_argument, render
from ..tool_registry import ToolSpec, object_schema
from ._shared import (
    PROJECT_SCHEMA,
    bool_argument,
    optional_int,
    optional_string,
    project_argument,
    required_string,
)

DESCRIPTION = (
    "Show a source-preserving structural overview of one loaded unit. outline=true (default) returns "
    "only structural rows; outline=false adds statements, expressions, and other detailed rows. Optional "
    "module selector, kinds, and inclusive line bounds narrow the view. Rows carry original source slices "
    "from the parser. This is a source overview, not lint findings or a change review. Default 10 rows, "
    "maximum 50."
)

_CACHE_LIMIT = 16
_CACHE: OrderedDict[tuple[object, ...], ReviewDocument] = OrderedDict()
_CACHE_LOCK = threading.Lock()


def _schema() -> dict[str, object]:
    return object_schema(
        {
            "project": PROJECT_SCHEMA,
            "unit": {"type": "string", "minLength": 1, "description": "Loaded unit name or key."},
            "module": {"type": "string", "minLength": 1, "description": "Optional parser module selector."},
            "kinds": {
                "description": "Optional review row kind or comma-separated kinds.",
                "oneOf": [
                    {"type": "string", "minLength": 1},
                    {"type": "array", "items": {"type": "string", "minLength": 1}, "minItems": 1},
                ],
            },
            "start_line": {"type": "integer", "minimum": 1},
            "end_line": {"type": "integer", "minimum": 1},
            "outline": {"type": "boolean", "default": True},
            "include_comments": {"type": "boolean", "default": False},
            "include_literals": {"type": "boolean", "default": False},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
        },
        required=("unit",),
    )


def _kinds_value(value: object) -> str | tuple[str, ...] | None:
    if value is None:
        return None
    if isinstance(value, str):
        if not value.strip():
            raise InputError("kinds must not be empty")
        return value
    if (
        isinstance(value, list)
        and value
        and all(isinstance(item, str) and item for item in cast("list[object]", value))
    ):
        return tuple(cast("list[str]", value))
    raise InputError("kinds must be a non-empty string or list of non-empty strings")


def _cache_get(key: tuple[object, ...]) -> ReviewDocument | None:
    with _CACHE_LOCK:
        document = _CACHE.get(key)
        if document is not None:
            _CACHE.move_to_end(key)
        return document


def _cache_put(key: tuple[object, ...], document: ReviewDocument) -> None:
    with _CACHE_LOCK:
        _CACHE[key] = document
        _CACHE.move_to_end(key)
        while len(_CACHE) > _CACHE_LIMIT:
            _CACHE.popitem(last=False)


def _row(path: str, item: ReviewRow) -> str:
    where = f"{path}:{item.line}" if item.line is not None else path
    label = clip_cell(item.kind)
    if item.name is not None:
        label += " " + clip_cell(item.name)
    parts = [where, label]
    if item.module_path:
        parts.append("module=" + clip_cell(item.module_path))
    if item.source:
        parts.append(inline_source(item.source))
    if item.written is not None:
        parts.append("written=" + inline_source(item.written))
    if item.clamped:
        parts.append("clamped")
    return "  ".join(parts)


def _run(
    view: ProjectView,
    *,
    unit: str,
    module: str | None,
    kinds: str | tuple[str, ...] | None,
    start_line: int | None,
    end_line: int | None,
    outline: bool,
    include_comments: bool,
    include_literals: bool,
    limit: int,
) -> str:
    path = view.source_path_for_unit(unit)
    source = view.read_source(path)
    source_digest = hashlib.sha256(source.encode("utf-8")).hexdigest()
    key = (
        view.generation_id,
        source_digest,
        path,
        module,
        kinds,
        start_line,
        end_line,
        outline,
        include_comments,
        include_literals,
        limit,
    )
    document = _cache_get(key)
    if document is None:
        try:
            document = review_source_text(
                source,
                name=path,
                module=module,
                kinds=kinds,
                start_line=start_line,
                end_line=end_line,
                outline=outline,
                include_comments=include_comments,
                include_literals=include_literals,
                limit=limit + 1,
                log_failures=False,
            )
        except (ReviewFilterError, ValueError) as exc:
            raise InputError(str(exc)) from None
        except PARSE_FAILURES as exc:
            raise SourceDataError(f"Could not build review rows for {path}: {exc}") from None
        _cache_put(key, document)

    all_rows = list(document.rows)
    has_more = len(all_rows) > limit
    shown = all_rows[:limit]
    rows = [_row(path, item) for item in shown]
    notes: list[str] = []
    if has_more:
        notes.append(f"More rows exist; showing {limit}. Narrow module/kinds/lines or raise limit (maximum 50).")
    if not shown:
        notes.append("No review rows match this range or filter.")
    header = [
        f"project={view.name}  review {clip_cell(unit)}  file={path}"
        f"  outline={'true' if outline else 'false'}: {len(shown)} row" + ("" if len(shown) == 1 else "s")
    ]
    return render(header, rows, notes=notes)


async def _handle(args: Mapping[str, object], context: ToolContext) -> str:
    project = project_argument(args)
    unit = required_string(args, "unit")
    module = optional_string(args, "module")
    kinds = _kinds_value(args.get("kinds"))
    start_line = optional_int(args, "start_line")
    end_line = optional_int(args, "end_line")
    if start_line is not None and start_line < 1:
        raise InputError("start_line must be positive")
    if end_line is not None and end_line < 1:
        raise InputError("end_line must be positive")
    if start_line is not None and end_line is not None and start_line > end_line:
        raise InputError("start_line must not be after end_line")
    outline = bool_argument(args, "outline", True)
    include_comments = bool_argument(args, "include_comments", False)
    include_literals = bool_argument(args, "include_literals", False)
    limit = limit_argument(args, "limit", 10, 50)

    async with context.sessions.use(project) as view:
        return await asyncio.to_thread(
            _run,
            view,
            unit=unit,
            module=module,
            kinds=kinds,
            start_line=start_line,
            end_line=end_line,
            outline=outline,
            include_comments=include_comments,
            include_literals=include_literals,
            limit=limit,
        )


TOOL = ToolSpec(
    name="review",
    title="Review structural source rows",
    description=DESCRIPTION,
    input_schema=_schema(),
    handler=_handle,
)
