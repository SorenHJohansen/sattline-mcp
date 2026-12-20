from __future__ import annotations

import ast
from pathlib import Path

from sattline_mcp.tool_registry import all_tools

ROOT = Path(__file__).parents[1]
SRC = ROOT / "src" / "sattline_mcp"
ALLOWED_PARSER_MODULES = {
    "sattline_parser",
    "sattline_parser.api",
    "sattline_parser.outcomes",
    "sattline_parser.project",
    "sattline_parser.review",
}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            names.add(node.module)
    return names


def test_only_parser_api_imports_the_parser() -> None:
    for path in sorted(SRC.rglob("*.py")):
        if path.name == "parser_api.py":
            continue
        for module in _imports(path):
            assert module != "sattline_parser" and not module.startswith("sattline_parser."), (
                f"{path} imports {module}; use parser_api instead"
            )


def test_parser_api_uses_only_documented_public_modules() -> None:
    modules = _imports(SRC / "parser_api.py")
    parser_modules = {
        module for module in modules if module == "sattline_parser" or module.startswith("sattline_parser.")
    }
    assert parser_modules
    assert parser_modules <= ALLOWED_PARSER_MODULES


def test_tool_registry_is_complete_and_has_one_handler_per_name() -> None:
    tools = all_tools()
    assert [tool.name for tool in tools] == [
        "locate",
        "show_source",
        "related",
        "search",
        "facts",
        "contract",
        "review",
    ]
    for tool in tools:
        assert tool.description
        assert tool.title
        assert tool.handler is not None
        assert tool.input_schema["type"] == "object"
        assert tool.input_schema["additionalProperties"] is False
