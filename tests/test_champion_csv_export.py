"""Tests for champion CSV export variants built by the dashboard UI."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
APP_JS = ROOT / "dashboard" / "static" / "app.js"


def extract_function(source: str, name: str) -> str:
    start = source.index(f"function {name}(")
    brace = source.index("{", start)
    depth = 0
    for index in range(brace, len(source)):
        char = source[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[start : index + 1]
    raise AssertionError(f"Unterminated function {name}")


def run_champion_csv(groups, extra_columns, mode):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is required for JS export tests")
    source = APP_JS.read_text(encoding="utf-8")
    helpers = "\n".join(
        extract_function(source, name)
        for name in ("toNum", "csvField", "csvAggNumber", "buildChampionCsv")
    )
    payload = json.dumps(
        {"groups": groups, "extraColumns": extra_columns, "mode": mode}
    )
    script = f"""
{helpers}
const input = {payload};
process.stdout.write(buildChampionCsv(input.groups, input.extraColumns, input.mode));
"""
    result = subprocess.run(
        [node, "-e", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    return result.stdout


@pytest.fixture()
def sample():
    groups = [
        {
            "key": "Xayah",
            "agg": {
                "total": 10,
                "wins": 6,
                "losses": 4,
                "winrate": 60.0,
                "kda": 3.456,
                "score": 61.2,
                "cspm": 7.8,
                "vspm": 1.1,
                "kp": 55.5,
                "damage": 25000.4,
                "gpm": 430.6,
            },
            "stats": {
                "cpi_laning": 58.1,
                "cpi_economy": 62.3,
                "team_damage_pct": 27.4,
                "reached_31m": 80.0,
            },
        }
    ]
    extra_columns = [
        {"key": "cpi_laning", "label": "CPI Laning", "type": "number"},
        {"key": "cpi_economy", "label": "CPI Economy", "type": "number"},
        {"key": "team_damage_pct", "label": "Team damage %", "type": "number"},
        {"key": "reached_31m", "label": "Reached 31m", "type": "bool"},
    ]
    return groups, extra_columns


def parse_csv(text):
    return [line.split(",") for line in text.strip().splitlines()]


def test_full_mode_includes_cpi_and_all_extra_stats(sample):
    groups, extra_columns = sample
    rows = parse_csv(run_champion_csv(groups, extra_columns, "all"))
    assert rows[0][:7] == [
        "Champion",
        "Games",
        "Wins",
        "Losses",
        "Winrate %",
        "KDA",
        "CPI",
    ]
    assert "CPI Laning" in rows[0]
    assert "Team damage %" in rows[0]
    assert "Reached 31m %" in rows[0]
    assert rows[1][0] == "Xayah"
    assert rows[1][6] == "61.2"


def test_no_cpi_mode_removes_cpi_and_pillar_stats(sample):
    groups, extra_columns = sample
    rows = parse_csv(run_champion_csv(groups, extra_columns, "no_cpi"))
    headers = rows[0]
    assert "CPI" not in headers
    assert not any(h.startswith("CPI ") for h in headers)
    assert "Team damage %" in headers
    assert "Reached 31m %" in headers
    assert headers.index("KDA") + 1 == headers.index("CS/M")
    assert len(rows[1]) == len(headers)
    assert rows[1][headers.index("Team damage %")] == "27.4"


def test_cpi_only_mode_contains_champion_and_cpi(sample):
    groups, extra_columns = sample
    rows = parse_csv(run_champion_csv(groups, extra_columns, "cpi_only"))
    assert rows == [["Champion", "CPI"], ["Xayah", "61.2"]]
