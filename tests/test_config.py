from pathlib import Path

import pytest

from main import (
    discover_params_file,
    load_params_file,
    normalize_api_key,
    resolve_output_filename,
)


def test_load_params_file_supports_comments_quotes_and_aliases(tmp_path):
    path = tmp_path / "params.txt"
    path.write_text(
        """
# Riot credentials
api-key="RGAPI-test-key"
riot_id: GameName#TAG
matches=25
mode=solo
filename='my_stats'

; another comment
""",
        encoding="utf-8",
    )

    params = load_params_file(path)

    assert params == {
        "api_key": "RGAPI-test-key",
        "riot_id": "GameName#TAG",
        "count": "25",
        "queue": "solo",
        "output": "my_stats",
    }


def test_load_params_file_supports_date_and_region_aliases(tmp_path):
    from_date_path = tmp_path / "date-a.txt"
    from_date_path.write_text(
        "from_date=2026-01-01\nuntil_date=2026-02-01\nregion=asia\n",
        encoding="utf-8",
    )
    assert load_params_file(from_date_path) == {
        "start_date": "2026-01-01",
        "end_date": "2026-02-01",
        "region": "asia",
    }

    since_path = tmp_path / "date-b.txt"
    since_path.write_text(
        "since=2026-03-01\nto_date=2026-04-01\ncluster=americas\n",
        encoding="utf-8",
    )
    assert load_params_file(since_path) == {
        "start_date": "2026-03-01",
        "end_date": "2026-04-01",
        "region": "americas",
    }


def test_load_params_file_rejects_lines_without_key_value(tmp_path):
    path = tmp_path / "params.txt"
    path.write_text("api_key=test\nthis line is invalid\n", encoding="utf-8")

    with pytest.raises(ValueError, match="expected 'key=value'"):
        load_params_file(path)


def test_discover_params_file_finds_default_name(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert discover_params_file() is None

    (tmp_path / "params.txt").write_text("count=1\n", encoding="utf-8")
    assert discover_params_file() == Path("params.txt")


def test_output_filename_can_always_include_timestamp(tmp_path):
    path = resolve_output_filename(
        "stats_GameName_TAG", output_dir=tmp_path, force_timestamp=True
    )

    assert path.parent == tmp_path
    assert path.name.startswith("stats_GameName_TAG_")
    date_part, time_part = path.name.rsplit("_", 2)[-2:]
    assert len(date_part) == 8 and date_part.isdigit()
    assert len(time_part) == 6 and time_part.isdigit()


def test_output_filename_stays_exact_without_timestamp_collision(tmp_path):
    path = resolve_output_filename("stats_GameName_TAG", output_dir=tmp_path)

    assert path == tmp_path / "stats_GameName_TAG"


def test_normalize_api_key_removes_duplicate_prefix():
    assert (
        normalize_api_key("RGAPI-RGAPI-1234-5678")
        == "RGAPI-1234-5678"
    )
    assert normalize_api_key("  RGAPI-1234-5678  ") == "RGAPI-1234-5678"
