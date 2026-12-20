from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from sattline_mcp.errors import InputError
from sattline_mcp.parser_api import ModuleNode, ResolvedDefinition, ResolvedReference
from sattline_mcp.tools import related
from tests.sources import CONTRACT_SOURCE
from tests.support import StubView, invoke, make_app, make_single_project


class _IndexStub:
    def __init__(
        self,
        *,
        definitions: dict[str, object] | None = None,
        references: dict[str, tuple[object, ...]] | None = None,
        tree: object | None = None,
    ) -> None:
        self._definitions = definitions or {}
        self._references = references or {}
        self._tree = tree

    def definition(self, key: str) -> object | None:
        return self._definitions.get(key)

    def references_to(self, key: str) -> tuple[object, ...]:
        return self._references.get(key, ())

    def module_tree(self, unit_key: str) -> object:
        del unit_key
        return self._tree


class _RaisingRelatedIndex:
    def definitions_at(self, file_key: str, line: int, column: int | None = None) -> object:
        del file_key, line, column
        raise ValueError("bad location")

    def references_at(self, file_key: str, line: int, column: int | None = None) -> object:
        del file_key, line, column
        raise ValueError("bad location")


def _definition(
    *,
    key: str = "D",
    name: str = "Counter",
    module_path: tuple[str, ...] = ("Main",),
    span: object | None = None,
) -> ResolvedDefinition:
    return cast(
        ResolvedDefinition,
        SimpleNamespace(
            key=key,
            name=name,
            program="Main",
            module_path=module_path,
            field_path=(),
            span=span if span is not None else SimpleNamespace(line=2, column=3),
            kind=SimpleNamespace(value="variable"),
        ),
    )


def _reference(
    *,
    program: str | None = "Main",
    target_key: str | None = None,
    text: str = "Ref",
    line: int = 2,
    column: int = 3,
    module_path: tuple[str, ...] = ("Main",),
    kind: str = "variable",
    access_role: object | None = SimpleNamespace(value="read"),
    unresolved_reason: object | None = None,
) -> ResolvedReference:
    return cast(
        ResolvedReference,
        SimpleNamespace(
            program=program,
            target_key=target_key,
            kind=SimpleNamespace(value=kind),
            text=text,
            line=line,
            column=column,
            module_path=module_path,
            access_role=access_role,
            unresolved_reason=unresolved_reason,
        ),
    )


def _node(
    *,
    kind: str,
    name: str = "Node",
    path: tuple[str, ...] = ("Main",),
    target_key: str | None = None,
    definition_key: str | None = None,
    children: tuple[object, ...] = (),
) -> ModuleNode:
    return cast(
        ModuleNode,
        SimpleNamespace(
            kind=SimpleNamespace(value=kind),
            name=name,
            path=path,
            target_key=target_key,
            definition_key=definition_key,
            children=children,
        ),
    )


def test_related_references_members_and_truncation_with_real_source(tmp_path: Path) -> None:
    app = make_app(make_single_project(tmp_path, source=CONTRACT_SOURCE))
    main = str((tmp_path / "plant" / "Main.s").resolve())

    async def scenario() -> None:
        references = await invoke(
            app,
            "related",
            {"file": main, "line": 34, "column": 7, "limit": 1},
        )
        assert "targets=Gain" in references
        assert "Showing 1 of" in references

        unresolved = await invoke(
            app,
            "related",
            {"file": main, "line": 35, "column": 7, "limit": 10},
        )
        assert "unresolved=no-selected-owner" in unresolved
        assert "to=" not in unresolved.splitlines()[1]

        members = await invoke(
            app,
            "related",
            {"file": main, "line": 20, "relation": "members", "limit": 2},
        )
        assert "Showing 2 of 4 members" in members

        missing_node = await invoke(
            app,
            "related",
            {"file": main, "line": 34, "relation": "members"},
        )
        assert "The module path at this position has no tree node" in missing_node

        with pytest.raises(InputError, match="relation must be"):
            await invoke(app, "related", {"file": main, "line": 1, "relation": "bogus"})
        with pytest.raises(InputError, match="line and column must be positive"):
            await invoke(app, "related", {"file": main, "line": 0})
        with pytest.raises(InputError, match="line and column must be positive"):
            await invoke(app, "related", {"file": main, "line": 1, "column": 0})

    asyncio.run(scenario())


def test_related_row_helpers_cover_optional_fields() -> None:
    view = StubView(source_paths={"Main": "/p/Main.s"})
    declaration = cast(
        ResolvedDefinition,
        SimpleNamespace(
            key="D",
            name="Counter",
            program="Main",
            module_path=(),
            field_path=(),
            span=None,
            kind=SimpleNamespace(value="variable"),
        ),
    )
    assert related._declaration_row(view, declaration) == "/p/Main.s  declaration  variable  Counter"
    declaration_with_module = _definition(module_path=("Main", "TypeDef:T"))
    assert "module=Main.TypeDef:T" in related._declaration_row(view, declaration_with_module)

    reference = _reference(program=None, target_key=None, access_role=None, unresolved_reason=None)
    assert related._reference_row(view, reference, None) == "-  variable  Ref"
    none_role = _reference(
        access_role=SimpleNamespace(value="none"),
        unresolved_reason=SimpleNamespace(value="none"),
    )
    assert related._reference_row(view, none_role, None) == "/p/Main.s:2:3  variable  Ref"
    unresolved = _reference(
        target_key=None,
        access_role=SimpleNamespace(value="mapping-target"),
        unresolved_reason=SimpleNamespace(value="no-selected-owner"),
    )
    assert related._reference_row(view, unresolved, None) == (
        "/p/Main.s:2:3  variable  Ref  role=mapping-target  unresolved=no-selected-owner"
    )
    resolved = _reference(access_role=SimpleNamespace(value="read"))
    assert related._reference_row(view, resolved, "Counter") == "/p/Main.s:2:3  variable  Ref  to=Counter  role=read"


def test_related_module_path_resolution_branches() -> None:
    tree = SimpleNamespace(root=SimpleNamespace(path=("Root",)), nodes=())
    view = StubView(index=_IndexStub(tree=tree))
    assert related._module_path_for_position(
        view,
        "Main.s",
        (_definition(module_path=()), _definition(module_path=("D",))),
        (),
    ) == ("D",)
    assert related._module_path_for_position(
        view,
        "Main.s",
        (_definition(module_path=()),),
        (_reference(module_path=()), _reference(module_path=("U",))),
    ) == ("U",)
    assert related._module_path_for_position(
        view,
        "Main.s",
        (_definition(module_path=()),),
        (_reference(module_path=()),),
    ) == ("Root",)

    empty_root = StubView(index=_IndexStub(tree=SimpleNamespace(root=SimpleNamespace(path=()), nodes=())))
    assert (
        related._module_path_for_position(
            empty_root,
            "Main.s",
            (),
            (),
        )
        is None
    )


def test_related_instance_and_member_row_edges() -> None:
    view = StubView(
        source_paths={"Main": "/p/Main.s"},
        index=_IndexStub(definitions={"D": SimpleNamespace(name="Target")}),
    )
    assert related._instance_reference(view, _node(kind="instance", target_key=None)) is None
    assert related._instance_reference(view, _node(kind="instance", target_key="T")) is None

    matching = _reference(target_key="T", module_path=("Main",), kind="moduletype")
    ambiguous_view = StubView(
        source_paths={"Main": "/p/Main.s"},
        index=_IndexStub(references={"T": (matching, matching)}),
    )
    instance = _node(kind="instance", target_key="T", path=("Main", "Pump"))
    assert related._instance_reference(ambiguous_view, instance) is None
    assert related._member_row(ambiguous_view, instance) == "-  instance  Node  module=Main.Pump"

    no_target = _node(kind="instance", target_key=None, path=("Main",))
    assert related._member_row(view, no_target) == "-  instance  Node  module=Main"

    definition_node = _node(kind="definition", definition_key=None, path=())
    assert related._member_row(view, definition_node) == "-  definition  Node  module=-"

    declaration_view = StubView(
        source_paths={"Main": "/p/Main.s"},
        index=_IndexStub(
            definitions={
                "D": SimpleNamespace(
                    name="Counter",
                    program="Main",
                    span=SimpleNamespace(line=2, column=3),
                )
            }
        ),
    )
    with_definition = _node(kind="definition", definition_key="D", path=("Main", "Counter"))
    assert related._member_row(declaration_view, with_definition) == (
        "/p/Main.s:2:3  definition  Node  module=Main.Counter"
    )


def test_related_members_handles_missing_path_node_and_empty_children() -> None:
    no_path_view = StubView(index=_IndexStub(tree=SimpleNamespace(root=SimpleNamespace(path=()), nodes=())))
    out = related._members(no_path_view, "/p/Main.s", "Main.s", 1, None, 5, (), ())
    assert "0 members" in out
    assert "No enclosing module was found" in out

    tree = SimpleNamespace(root=SimpleNamespace(path=("Main",)), nodes=())
    missing_node_view = StubView(index=_IndexStub(tree=tree))
    out = related._members(
        missing_node_view,
        "/p/Main.s",
        "Main.s",
        1,
        None,
        5,
        (_definition(module_path=("Main",)),),
        (),
    )
    assert "0 members" in out
    assert "has no tree node" in out

    node = _node(kind="root", path=("Main",), children=())
    tree_with_node = SimpleNamespace(root=node, nodes=(node,))
    empty_node_view = StubView(index=_IndexStub(tree=tree_with_node))
    out = related._members(
        empty_node_view,
        "/p/Main.s",
        "Main.s",
        1,
        None,
        5,
        (_definition(module_path=("Main",)),),
        (),
    )
    assert "0 members" in out
    assert "This module has no child members" in out


def test_related_references_deduplication_fallback_and_truncation() -> None:
    target = _definition(key="T", name="Counter")
    duplicate_declarations = (target, target)
    reference = _reference(target_key="T")
    index = _IndexStub(
        definitions={"T": target},
        references={"T": (reference, reference)},
    )
    view = StubView(source_paths={"Main": "/p/Main.s"}, index=index)
    out = related._references(
        view,
        "/p/Main.s",
        2,
        None,
        1,
        view.index,
        duplicate_declarations,
        (),
    )
    assert "Showing 1 of 2 related rows" in out
    assert "targets=Counter" in out
    assert out.count("declaration  variable  Counter") == 1

    unresolved_ref = _reference(program=None, target_key=None, text="RefA")
    missing_ref = _reference(program=None, target_key="Missing", text="RefB")
    fallback_view = StubView(source_paths={"Main": "/p/Main.s"}, index=index)
    out = related._references(
        fallback_view,
        "/p/Main.s",
        2,
        None,
        5,
        fallback_view.index,
        (),
        (unresolved_ref, missing_ref),
    )
    assert "targets=" not in out
    assert "variable  RefA" in out
    assert "variable  RefB" in out

    seen_target_view = StubView(source_paths={"Main": "/p/Main.s"}, index=index)
    out = related._references(
        seen_target_view,
        "/p/Main.s",
        2,
        None,
        5,
        seen_target_view.index,
        (),
        (reference, reference),
    )
    assert out.count("targets=Counter") == 1

    empty_view = StubView(source_paths={"Main": "/p/Main.s"}, index=index)
    empty = related._references(
        empty_view,
        "/p/Main.s",
        2,
        None,
        5,
        empty_view.index,
        (),
        (),
    )
    assert "0 rows" in empty
    assert "No declaration or reference" in empty


def test_related_maps_index_value_errors_to_input_errors() -> None:
    view = StubView(index=_RaisingRelatedIndex(), loaded={"Main.s": "Main.s"})
    with pytest.raises(InputError, match="bad location"):
        related._run(
            view,
            file="Main.s",
            line=1,
            column=None,
            relation="references",
            limit=5,
        )
