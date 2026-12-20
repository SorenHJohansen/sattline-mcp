"""The only door to ``sattline-parser``.

Every other module imports parser names from here. This module re-exports
documented public names only and adds no parser behaviour.
"""

from __future__ import annotations

from sattline_parser import SourceSpan, split_source_lines
from sattline_parser.api import PARSE_FAILURES, source_text_for_parse
from sattline_parser.outcomes import ResolutionOutcome
from sattline_parser.project import (
    ContractOptionError,
    ContractQueryError,
    FactFamily,
    FactQueryError,
    FactQueryResult,
    FactRow,
    LoadMode,
    LoadValidation,
    ModuleContract,
    ModuleNode,
    ModuleNodeKind,
    ModuleTree,
    PatternSyntaxError,
    ProjectIndex,
    ProjectLoadError,
    ResolvedDefinition,
    ResolvedReference,
    SattLineProgram,
    SattLineProject,
    StructuralMatch,
    StructuralSearchResult,
    SymbolKind,
    module_contract,
    parse_structural_pattern,
    query_facts,
    search_structural,
    structural_node_catalog,
)
from sattline_parser.review import (
    ReviewDocument,
    ReviewFilterError,
    ReviewRow,
    review_source_text,
)

__all__ = [
    "ContractOptionError",
    "ContractQueryError",
    "FactFamily",
    "FactQueryError",
    "FactQueryResult",
    "FactRow",
    "LoadMode",
    "LoadValidation",
    "ModuleContract",
    "ModuleNode",
    "ModuleNodeKind",
    "ModuleTree",
    "PARSE_FAILURES",
    "PatternSyntaxError",
    "ProjectIndex",
    "ProjectLoadError",
    "ResolutionOutcome",
    "ResolvedDefinition",
    "ResolvedReference",
    "ReviewDocument",
    "ReviewFilterError",
    "ReviewRow",
    "SattLineProgram",
    "SattLineProject",
    "SourceSpan",
    "StructuralMatch",
    "StructuralSearchResult",
    "SymbolKind",
    "module_contract",
    "parse_structural_pattern",
    "query_facts",
    "review_source_text",
    "search_structural",
    "source_text_for_parse",
    "split_source_lines",
    "structural_node_catalog",
]
