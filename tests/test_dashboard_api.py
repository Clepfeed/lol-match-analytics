"""Flask API tests for the dashboard using temporary exports/params."""

from __future__ import annotations

import io
import time

import pandas as pd
import pytest

import dashboard.app as dashboard_app

SAMPLE_HEADER = (
    "match_id,match_date_utc,game_start_timestamp,duration_seconds,win,"
    "queue_id,champion,position,kills,deaths,assists,"
    "damage_to_champions,cs,cspm,gpm,team_damage_pct,team_gold_pct\n"
)
SAMPLE_ROWS = (
    "EUW1_1,2026-12-20 10:00,1797760800000,1800,True,420,Xayah,BOTTOM,"
    "5,2,5,24000,190,6.3,420,25,24\n"
    "EUW1_2,2026-12-21 10:00,1797847200000,1900,False,420,Ashe,BOTTOM,"
    "2,4,7,12000,170,5.4,380,18,22\n"
)


def write_sample_exports(exports):
    exports.mkdir(parents=True, exist_ok=True)
    (exports / "stats_tester_1234_20261221_101010.csv").write_text(
        SAMPLE_HEADER + SAMPLE_ROWS, encoding="utf-8"
    )


@pytest.fixture()
def api_client(tmp_path, monkeypatch):
    exports = tmp_path / "exports"
    write_sample_exports(exports)
    params = tmp_path / "params.txt"
    params.write_text(
        "api_key=RGAPI-test\n"
        "riot_id=Tester#1234\n"
        "count=20\n"
        "queue=solo\n"
        "fetch_mode=count\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        dashboard_app, "load_ddragon_json", lambda *args, **kwargs: {}
    )
    app = dashboard_app.create_app(
        exports_dir=exports, params_file=params
    )
    app.config["TESTING"] = True
    return app.test_client(), exports, params


def test_datasets_and_data_endpoints(api_client):
    client, _, _ = api_client

    datasets_resp = client.get("/api/datasets")
    assert datasets_resp.status_code == 200
    payload = datasets_resp.get_json()
    ids = [item["id"] for item in payload["datasets"]]
    assert "__all__" in ids
    assert "__main__" in ids
    assert "stats_tester_1234_20261221_101010.csv" in ids
    assert payload["default"] in ids

    data_resp = client.get("/api/data?dataset=__all__")
    assert data_resp.status_code == 200
    data = data_resp.get_json()
    assert data["dataset"] == "__all__"
    assert len(data["matches"]) == 2
    assert data["params_account"] == "Tester#1234"
    assert "meta" in data and "champions" in data["meta"]
    assert "cpi_laning" in data["columns"]
    assert {m["match_id"] for m in data["matches"]} == {
        "EUW1_1",
        "EUW1_2",
    }

    missing = client.get("/api/data?dataset=missing.csv")
    assert missing.status_code == 404


def test_spell_meta_prefers_standard_icons_over_mode_variants():
    spell_data = {
        "SummonerFlash": {
            "name": "Flash",
            "key": "4",
            "image": {"full": "SummonerFlash.png"},
        },
        "SummonerFlashJade": {
            "name": "Flash",
            "key": "74",
            "image": {"full": "SummonerFlash_Jade.png"},
        },
        "SummonerCherryFlash": {
            "name": "Flash",
            "key": "2202",
            "image": {"full": "SummonerCherryFlash.png"},
        },
        "SummonerExhaust": {
            "name": "Exhaust",
            "key": "3",
            "image": {"full": "SummonerExhaust.png"},
        },
        "SummonerExhaustJade": {
            "name": "Exhaust",
            "key": "73",
            "image": {"full": "SummonerExhaust_Jade.png"},
        },
    }
    images = dashboard_app._build_spell_images(spell_data)
    assert images == {
        "Flash": "SummonerFlash.png",
        "Exhaust": "SummonerExhaust.png",
    }


def test_local_match_date_keeps_timezone_offset(tmp_path, monkeypatch):
    from datetime import timedelta, timezone

    import dashboard.store as store_module

    monkeypatch.setattr(
        store_module, "LOCAL_TZ", timezone(timedelta(hours=3))
    )
    path = tmp_path / "match.csv"
    path.write_text(
        "match_id,match_date_utc,game_start_timestamp,duration_seconds,"
        "win,queue_id\n"
        "EUW1_1,2026-12-21 19:55,1797882943003,1499,True,420\n",
        encoding="utf-8",
    )
    df = dashboard_app.read_csv_file(path)
    records = dashboard_app.dataframe_to_records(df)

    assert records[0]["match_date_utc"] == "2026-12-21T19:55:00+00:00"
    assert records[0]["match_date_local"] == "2026-12-21T22:55:00+03:00"


def test_ddragon_version_refreshes_when_versions_file_changes(
    tmp_path, monkeypatch
):
    import os

    cache_dir = tmp_path / "ddragon"
    cache_dir.mkdir()
    versions = cache_dir / "versions.json"
    versions.write_text('["14.21.1"]', encoding="utf-8")
    os.utime(versions, (1000, 1000))
    monkeypatch.setattr(dashboard_app, "DDRAGON_DIR", cache_dir)
    monkeypatch.setattr(dashboard_app, "_ddragon_version_cache", None)

    assert dashboard_app.ddragon_version() == "14.21.1"

    versions.write_text('["16.24.1"]', encoding="utf-8")
    os.utime(versions, (2000, 2000))

    assert dashboard_app.ddragon_version() == "16.24.1"


def test_export_csv_and_xlsx_with_filters(api_client):
    client, _, _ = api_client

    csv_resp = client.post(
        "/api/export",
        json={"dataset": "__all__", "ids": ["EUW1_1"], "format": "csv"},
    )
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.mimetype
    text = csv_resp.data.decode("utf-8-sig")
    assert "EUW1_1" in text
    assert "EUW1_2" not in text
    assert "cpi_laning" not in text
    assert "cpi_combat" not in text

    xlsx_resp = client.post(
        "/api/export",
        json={
            "dataset": "__all__",
            "format": "xlsx",
            "start_date": "2026-12-21",
            "end_date": "2026-12-21",
        },
    )
    assert xlsx_resp.status_code == 200
    assert "spreadsheetml" in xlsx_resp.mimetype
    df = pd.read_excel(io.BytesIO(xlsx_resp.data))
    assert list(df["match_id"]) == ["EUW1_2"]
    assert "cpi_combat" not in df.columns

    bad_date = client.post(
        "/api/export",
        json={"dataset": "__all__", "start_date": "21.12.2026"},
    )
    assert bad_date.status_code == 400


def test_cpi_export_endpoint(api_client):
    client, _, _ = api_client
    resp = client.post(
        "/api/cpi-export",
        json={"dataset": "__all__", "format": "csv_ext"},
    )
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["filename"].endswith(".csv")
    assert payload["count"] == 2
    assert payload["content"].startswith(
        "match_id,cpi,L,E,C,D,O,weak_link_pen,team_ctx"
    )
    assert "EUW1_1" in payload["content"]
    assert "CPI (Composite Performance Index)" in payload["explanation"]

    filtered = client.post(
        "/api/cpi-export",
        json={"dataset": "__all__", "ids": ["EUW1_2"], "format": "txt"},
    )
    assert filtered.status_code == 200
    filtered_payload = filtered.get_json()
    assert filtered_payload["count"] == 1
    assert "EUW1_2 --" in filtered_payload["content"]


def test_settings_read_and_write_temp_params(api_client):
    client, _, params = api_client

    resp = client.get("/api/settings")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["params_file"] == str(params)
    assert payload["settings"]["riot_id"] == "Tester#1234"
    assert payload["settings"]["mode"] == "count"

    new_settings = {
        "api_key": "RGAPI-RGAPI-new-key",
        "riot_id": "Other#5678",
        "count": "5",
        "queue": "ranked",
        "output": "custom_out",
        "mode": "count",
        "start_date": "",
        "end_date": "",
    }
    save = client.post("/api/settings", json=new_settings)
    assert save.status_code == 200
    assert save.get_json()["ok"] is True
    assert save.get_json()["settings"]["api_key"] == "RGAPI-new-key"
    assert "riot_id=Other#5678" in params.read_text(encoding="utf-8")
    assert "fetch_mode=count" in params.read_text(encoding="utf-8")

    reread = client.get("/api/settings").get_json()["settings"]
    assert reread["riot_id"] == "Other#5678"
    assert reread["api_key"] == "RGAPI-new-key"
    assert reread["output"] == "custom_out"

    invalid = client.post(
        "/api/settings",
        json={**new_settings, "riot_id": "NoTag"},
    )
    assert invalid.status_code == 400


class FakePopen:
    calls: list[dict] = []

    def __init__(self, command, **kwargs):
        self.command = command
        self.kwargs = kwargs
        self.pid = 4321
        self.stdout = iter(
            [
                "[1/2] 2026-12-21 10:00 | Ranked Solo/Duo | Xayah (BOTTOM) | "
                "Win: True | 1st Death: Never | Lvl6: None | "
                "ItemDiff: N/A\n",
                " -> CSV:   exports/mock_export.csv\n",
            ]
        )
        self.returncode = None
        FakePopen.calls.append({"command": command, "kwargs": kwargs})

    def wait(self):
        self.returncode = 0
        return 0


def test_export_run_and_status_with_mock_popen(api_client, monkeypatch):
    client, _, params = api_client
    FakePopen.calls = []
    monkeypatch.setattr(dashboard_app, "EXPORT_JOBS", {})
    monkeypatch.setattr(
        dashboard_app.subprocess, "Popen", FakePopen
    )

    run = client.post(
        "/api/export/run",
        json={
            "api_key": "RGAPI-test",
            "riot_id": "Tester#1234",
            "count": "2",
            "queue": "solo",
            "output": "",
            "mode": "count",
            "start_date": "",
            "end_date": "",
            "save": True,
        },
    )
    assert run.status_code == 200
    run_payload = run.get_json()
    job_id = run_payload["job_id"]
    assert run_payload["saved"] is True
    assert run_payload["config"] == str(params)

    deadline = time.time() + 3
    job = None
    while time.time() < deadline:
        status = client.get(f"/api/export/status/{job_id}")
        assert status.status_code == 200
        job = status.get_json()
        if job["status"] in ("done", "error"):
            break
        time.sleep(0.02)

    assert job is not None
    assert job["status"] == "done"
    assert job["returncode"] == 0
    assert job["pid"] == 4321
    assert job["progress"] == {"current": 1, "total": 2}
    assert job["output"] == "exports/mock_export.csv"
    assert FakePopen.calls
    command = FakePopen.calls[0]["command"]
    assert str(dashboard_app.BASE_DIR / "main.py") in command
    assert "--config" in command
    assert str(params) in command

    missing = client.get("/api/export/status/does-not-exist")
    assert missing.status_code == 404


def test_old_csv_with_incomplete_schema_is_readable(api_client):
    client, exports, _ = api_client
    old_path = exports / "stats_old_acc_20261222_090000.csv"
    old_path.write_text(
        "match_id,match_date_utc,game_start_timestamp,duration_seconds,win,"
        "queue_id,champion,position,enemy_cc_subtracted_time,"
        "pick_order_turn,is_blind_pick\n"
        "EUW1_OLD,2026-12-22 09:00,1797930000000,1800,True,420,"
        "Xayah,BOTTOM,42,1,False\n",
        encoding="utf-8",
    )

    resp = client.get("/api/data?dataset=stats_old_acc_20261222_090000.csv")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert len(payload["matches"]) == 1
    record = payload["matches"][0]
    assert record["match_id"] == "EUW1_OLD"
    assert record["total_cc_dealt_sec"] == 42
    assert record["win"] is True
    assert "enemy_cc_subtracted_time" not in record
    assert "pick_order_turn" not in record
    assert "is_blind_pick" not in record


def test_multiple_accounts_in_exports_are_listed(api_client):
    client, exports, _ = api_client
    (exports / "stats_second_5678_20261221_120000.csv").write_text(
        SAMPLE_HEADER
        + "EUW1_3,2026-12-21 12:00,1797854400000,1700,True,420,"
        "Lucian,BOTTOM,7,1,4,30000,200,7.0,450,28,25\n",
        encoding="utf-8",
    )
    payload = client.get("/api/datasets").get_json()
    accounts = {item["account"] for item in payload["datasets"]}
    assert "tester#1234" in accounts
    assert "second#5678" in accounts
    all_ds = next(d for d in payload["datasets"] if d["id"] == "__all__")
    assert all_ds["rows"] == 3
