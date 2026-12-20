from __future__ import annotations

from types import SimpleNamespace

import pytest

from sattline_mcp.errors import InputError
from sattline_mcp.render import (
    clip_cell,
    clip_source_line,
    compact_value,
    enum_value,
    fit_rows,
    inline_source,
    limit_argument,
    location,
    outcome_label,
    render,
    split_words,
)


def test_fit_rows_keeps_whole_rows_and_reports_drops() -> None:
    kept, used, dropped = fit_rows(["aaa", "bbb", "ccc"], budget=8)
    assert kept == ["aaa", "bbb"]
    assert used == 8
    assert dropped == 1


def test_render_adds_explicit_budget_note() -> None:
    text = render(["header"], ["a" * 20, "b" * 20], budget=40)
    assert "header" in text
    assert "response budget reached: omitted 1 rendered rows" in text
    assert "b" * 20 not in text


def test_limit_argument_rejects_zero_bool_and_cap() -> None:
    assert limit_argument({}, "limit", 5, 10) == 5
    assert limit_argument({"limit": 10}, "limit", 5, 10) == 10
    for value in (0, 11, True, "5"):
        with pytest.raises(InputError):
            limit_argument({"limit": value}, "limit", 5, 10)


def test_clip_cell_shortens_and_replaces_pipes() -> None:
    assert clip_cell("a|b\n  c") == "a/b c"
    shortened = clip_cell("x" * 100, width=20)
    assert shortened == "xxxx [shortened]"
    assert clip_cell("x" * 100, width=5) == " [shortened]"


def test_clip_source_line_shortens_and_expands_tabs() -> None:
    assert clip_source_line("a\tb") == "a    b"
    shortened = clip_source_line("y" * 100, width=30)
    assert shortened == ("y" * 12) + " [line shortened]"
    assert clip_source_line("y" * 100, width=5) == " [line shortened]"


def test_inline_source_handles_none_and_escapes_line_breaks() -> None:
    assert inline_source(None) == ""
    assert inline_source("a\r\nb|c") == "a\\r\\nb/c"


def test_location_variants() -> None:
    assert location(None, 1, 2) == "-"
    assert location("", None) == "-"
    assert location("f.s", None) == "f.s"
    assert location("f.s", 3) == "f.s:3"
    assert location("f.s", 3, 4) == "f.s:3:4"


def test_enum_value_and_outcome_label_variants() -> None:
    assert enum_value(SimpleNamespace(value="read")) == "read"
    assert enum_value("plain") == "plain"
    assert outcome_label(None) == ""
    assert outcome_label(SimpleNamespace(kind="", reason="")) == ""
    assert outcome_label(SimpleNamespace(kind="resolved", reason="none")) == ""
    assert outcome_label(SimpleNamespace(kind="unresolved", reason="none")) == "unresolved"
    assert outcome_label(SimpleNamespace(kind="unresolved", reason="missing")) == "unresolved/missing"


def test_compact_value_covers_scalar_collections_and_objects() -> None:
    assert compact_value(None) is None
    assert compact_value(True) == "true"
    assert compact_value(False) == "false"
    assert compact_value(12) == "12"
    assert compact_value(1.5) == "1.5"
    assert compact_value("text") == "text"
    assert compact_value(()) is None
    assert compact_value([]) is None
    assert compact_value(("a", 2)) == "a/2"
    assert compact_value([1, 2]) == "1/2"
    assert compact_value({}) is None
    assert compact_value({"a": 1, "b": True, "c": None}) == "a=1,b=true,c=None"
    unknown = compact_value(object())
    assert unknown is not None and unknown.startswith("<object object at")


def test_split_words_filters_empty_parts_and_keeps_spacing() -> None:
    assert split_words("a, b /c, ") == ("a", " b ", "c")
    assert split_words("") == ()


def test_fit_rows_reports_no_drops_and_uses_overhead() -> None:
    kept, used, dropped = fit_rows([], budget=10, overhead=3)
    assert kept == []
    assert used == 3
    assert dropped == 0
    kept, used, dropped = fit_rows(["a"], budget=2, overhead=1)
    assert kept == []
    assert used == 1
    assert dropped == 1


def test_render_includes_notes_without_dropping_rows() -> None:
    text = render(["header"], ["row"], notes=["note"], budget=100)
    assert text == "header\nrow\nnote\n"
