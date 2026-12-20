from __future__ import annotations

import pytest

from sattline_mcp.errors import InputError
from sattline_mcp.render import fit_rows, limit_argument, render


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
