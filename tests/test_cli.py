"""CLI and configuration precedence tests for main.py."""

from __future__ import annotations

import contextlib
import io
from pathlib import Path

import main as main_mod


def invoke_main(tmp_path, monkeypatch, argv):
    monkeypatch.chdir(tmp_path)
    captured: dict = {}

    class FakeLimiter:
        def __init__(self, target_count=0):
            self.target_count = target_count
            self.downloaded_matches = 0

    class FakeClient:
        item_prices = {}
        runes_map = {}

        def __init__(self, api_key, limiter):
            captured["api_key"] = api_key
            captured["client_limiter"] = limiter

    def fake_resolve(game_name, tag_line, client, region_override=None):
        captured["riot_id"] = f"{game_name}#{tag_line}"
        captured["region_override"] = region_override
        return "puuid-1", "europe"

    def fake_iter(client, region_route, puuid, *args, **kwargs):
        captured["iter_args"] = args
        captured["iter_kwargs"] = kwargs
        return iter([])

    def fake_process(*args, **kwargs):
        captured["process_args"] = args
        captured["process_kwargs"] = kwargs
        return []

    monkeypatch.setattr(main_mod, "RiotRateLimiter", FakeLimiter)
    monkeypatch.setattr(main_mod, "RiotApiClient", FakeClient)
    monkeypatch.setattr(main_mod, "resolve_account_identity", fake_resolve)
    monkeypatch.setattr(
        main_mod, "iter_match_ids_with_fallback", fake_iter
    )
    monkeypatch.setattr(main_mod, "process_matches", fake_process)

    with contextlib.redirect_stdout(io.StringIO()):
        main_mod.main(argv)
    return captured


def test_cli_overrides_params_file_and_env(tmp_path, monkeypatch):
    params = tmp_path / "params.txt"
    params.write_text(
        "api_key=RGAPI-file\n"
        "riot_id=FileUser#1111\n"
        "count=3\n"
        "queue=normal\n"
        "region=asia\n"
        "output=file_out\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("RIOT_API_KEY", "RGAPI-env")
    monkeypatch.setenv("DEFAULT_RIOT_ID", "EnvUser#2222")

    captured = invoke_main(
        tmp_path,
        monkeypatch,
        [
            "--config",
            str(params),
            "--api-key",
            "RGAPI-cli",
            "--riot-id",
            "CliUser#3333",
            "--count",
            "1",
            "--queue",
            "solo",
            "--region",
            "europe",
            "--output",
            "cli_out",
            "--non-interactive",
        ],
    )

    assert captured["api_key"] == "RGAPI-cli"
    assert captured["riot_id"] == "CliUser#3333"
    assert captured["region_override"] == "europe"
    assert captured["iter_args"][0] == "&type=ranked"
    assert captured["iter_kwargs"]["allow_unfiltered_fallback"] is False
    process_kwargs = captured["process_kwargs"]
    assert process_kwargs["count"] == 1
    assert process_kwargs["allowed_queue_ids"] == {420}
    final_filename = captured["process_args"][5]
    assert Path(final_filename).name == "cli_out"


def test_params_file_overrides_environment(tmp_path, monkeypatch):
    params = tmp_path / "params.txt"
    params.write_text(
        "api_key=RGAPI-file\n"
        "riot_id=FileUser#1111\n"
        "count=2\n"
        "queue=normal\n"
        "region=americas\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("RIOT_API_KEY", "RGAPI-env")
    monkeypatch.setenv("DEFAULT_RIOT_ID", "EnvUser#2222")

    captured = invoke_main(
        tmp_path,
        monkeypatch,
        ["--config", str(params), "--non-interactive"],
    )

    assert captured["api_key"] == "RGAPI-file"
    assert captured["riot_id"] == "FileUser#1111"
    assert captured["region_override"] == "americas"
    assert captured["iter_args"][0] == "&type=normal"
    assert captured["process_kwargs"]["count"] == 2
    assert captured["process_kwargs"]["allowed_queue_ids"] == {400, 430, 490}
    assert captured["iter_kwargs"]["allow_unfiltered_fallback"] is False


def test_main_allow_unfiltered_fallback_is_opt_in(tmp_path, monkeypatch):
    monkeypatch.delenv("RIOT_API_KEY", raising=False)
    monkeypatch.delenv("DEFAULT_RIOT_ID", raising=False)

    base_argv = [
        "--api-key",
        "RGAPI-test",
        "--riot-id",
        "Tester#1234",
        "--count",
        "1",
        "--queue",
        "solo",
        "--non-interactive",
    ]
    default_run = invoke_main(
        tmp_path,
        monkeypatch,
        base_argv + ["--output", "default_fallback"],
    )
    assert default_run["iter_kwargs"]["allow_unfiltered_fallback"] is False

    opt_in_run = invoke_main(
        tmp_path,
        monkeypatch,
        base_argv
        + ["--output", "opt_in_fallback", "--allow-unfiltered-fallback"],
    )
    assert opt_in_run["iter_kwargs"]["allow_unfiltered_fallback"] is True
    assert (
        Path(opt_in_run["process_args"][5]).name == "opt_in_fallback"
    )
