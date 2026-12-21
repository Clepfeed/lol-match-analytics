"""Contract test: every export column is handled by the dashboard UI schema."""

from __future__ import annotations

from pathlib import Path
import re

from match_core.schema import EXPORT_COLUMNS, UI_DETAIL_HIDDEN_COLUMNS

ROOT = Path(__file__).resolve().parents[1]
APP_JS = ROOT / "dashboard" / "static" / "app.js"

# Columns computed by the dashboard rather than written by the exporter.
DERIVED_UI_COLUMNS = {
    "score",
    "cpi_laning",
    "cpi_economy",
    "cpi_combat",
    "cpi_discipline",
    "cpi_objectives",
    "cpi_weak_link_pen",
    "cpi_team_context",
    "cpi_bounty_adj",
    "cpi_dgr",
    "cpi_reason",
}


def parse_ui_schema():
    source = APP_JS.read_text(encoding="utf-8")

    groups_match = re.search(
        r"const DETAIL_GROUPS\s*=\s*\[(.*?)\n\];", source, re.DOTALL
    )
    assert groups_match, "DETAIL_GROUPS not found in app.js"
    pairs = re.findall(
        r'\[\s*"([^"]+)"\s*,\s*"([^"]*)"\s*\]', groups_match.group(1)
    )
    group_keys = [key for key, _ in pairs]

    hidden_match = re.search(
        r"const DETAIL_HIDDEN_COLUMNS\s*=\s*new Set\(\[(.*?)\]\);",
        source,
        re.DOTALL,
    )
    assert hidden_match, "DETAIL_HIDDEN_COLUMNS not found in app.js"
    hidden_keys = re.findall(r'"([^"]+)"', hidden_match.group(1))
    return group_keys, hidden_keys


def test_all_export_columns_are_covered_by_ui_groups_or_hidden_list():
    group_keys, hidden_keys = parse_ui_schema()
    export_set = set(EXPORT_COLUMNS)

    assert len(group_keys) == len(set(group_keys)), "duplicate keys in DETAIL_GROUPS"
    assert len(hidden_keys) == len(set(hidden_keys)), "duplicate hidden keys"

    known_ui = set(group_keys) | set(hidden_keys)
    missing = export_set - known_ui
    assert not missing, f"Export columns not handled by UI: {sorted(missing)}"

    overlap = set(group_keys) & set(hidden_keys)
    assert not overlap, f"Columns both shown and hidden: {sorted(overlap)}"


def test_hidden_fields_match_core_schema():
    _, hidden_keys = parse_ui_schema()
    assert set(hidden_keys) == set(UI_DETAIL_HIDDEN_COLUMNS)
    assert set(hidden_keys) <= set(EXPORT_COLUMNS)


def test_no_dead_keys_in_detail_groups():
    group_keys, _ = parse_ui_schema()
    allowed = set(EXPORT_COLUMNS) | DERIVED_UI_COLUMNS
    dead = set(group_keys) - allowed
    assert not dead, f"Unknown/dead keys in DETAIL_GROUPS: {sorted(dead)}"
