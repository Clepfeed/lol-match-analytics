"""Schema contract tests for match exports and dashboard ingestion.

The count exporter (main.py) and the date-range exporter (main_date_range.py)
must always write the same CSV schema, otherwise merged datasets get blank
columns and CPI is calculated from incomplete data.
"""

import contextlib
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import warnings

import pandas as pd

warnings.filterwarnings("ignore", category=pd.errors.PerformanceWarning)

import dashboard.app as dashboard_app
import main as main_mod
import main_date_range

ITEM_PRICES = {
    3031: {"name": "Infinity Edge", "gold": 3400, "is_completed": True},
    3006: {"name": "Berserker's Greaves", "gold": 1100, "is_completed": False},
    6672: {"name": "Kraken Slayer", "gold": 3100, "is_completed": True},
}

EXPECTED_MATCH_COLUMNS = [
    "match_id",
    "match_date_utc",
    "match_date_local",
    "game_start_timestamp",
    "patch",
    "queue_name",
    "queue_id",
    "game_mode",
    "side",
    "duration_formatted",
    "duration_seconds",
    "win",
    "champion",
    "position",
    "primary_rune",
    "summoner_spell_1",
    "summoner_spell_2",
    "summoner_spells",
    "kills",
    "deaths",
    "assists",
    "kda",
    "kill_participation_pct",
    "first_death_timestamp",
    "first_death_seconds",
    "deaths_before_objective_60s",
    "isolated_deaths",
    "solo_deaths",
    "solo_kills",
    "first_blood_kill",
    "first_blood_assist",
    "first_blood_victim",
    "deaths_by_enemy_jungler_at_15",
    "gold_unspent_at_death_avg",
    "bounties_collected",
    "bounties_given",
    "team_kill_bounties_total",
    "teammates_bounties_total",
    "teammates_bounties_with_me",
    "teammates_bounties_without_me",
    "team_bounties_with_me",
    "team_bounties_without_me",
    "team_bounties_presence_pct",
    "team_kill_bounties_count",
    "teammates_bounties_with_me_count",
    "teammates_bounties_without_me_count",
    "team_objective_bounties_total",
    "team_bounties_total",
    "turret_plates_taken",
    "opp_turret_plates_taken",
    "first_tower_kill",
    "first_tower_assist",
    "damage_to_turrets",
    "damage_to_champions",
    "team_damage_pct",
    "damage_taken_pct",
    "damage_self_mitigated",
    "total_cc_dealt_sec",
    "time_ccing_others",
    "level_6_timestamp",
    "level_6_seconds",
    "item_1_completed_timestamp",
    "item_2_completed_timestamp",
    "item_1_time_diff_vs_opp",
    "item_1_time_diff_vs_opp_sec",
    "item0",
    "item1",
    "item2",
    "item3",
    "item4",
    "item5",
    "item6",
    "item7",
    "vision_score",
    "control_wards_bought",
    "wards_cleared",
    "wards_placed",
    "gold_earned",
    "team_gold_pct",
    "gpm",
    "cs",
    "cspm",
    "lane_opponent",
    "kills_at_15",
    "deaths_at_15",
    "assists_at_15",
    "opp_kills_at_15",
    "opp_deaths_at_15",
    "opp_assists_at_15",
    "opp_kills_on_me_at_15",
    "opp_kills_on_teammates_at_15",
    "gold_diff_at_15",
    "cs_diff_at_15",
    "level_diff_at_15",
    "team_kills_at_15",
    "team_deaths_at_15",
    "team_gold_diff_at_15",
    "top_gold_diff_at_15",
    "jungle_gold_diff_at_15",
    "mid_gold_diff_at_15",
    "bottom_gold_diff_at_15",
    "support_gold_diff_at_15",
    "reached_31m",
    "kills_at_31",
    "deaths_at_31",
    "assists_at_31",
    "opp_kills_at_31",
    "opp_deaths_at_31",
    "opp_assists_at_31",
    "opp_kills_on_me_at_31",
    "opp_kills_on_teammates_at_31",
    "cs_at_31",
    "gold_at_31",
    "level_at_31",
    "gold_diff_at_31",
    "cs_diff_at_31",
    "level_diff_at_31",
    "team_kills_at_31",
    "team_deaths_at_31",
    "team_gold_diff_at_31",
    "top_gold_diff_at_31",
    "jungle_gold_diff_at_31",
    "mid_gold_diff_at_31",
    "bottom_gold_diff_at_31",
    "support_gold_diff_at_31",
    "dragons_team_at_31",
    "dragons_enemy_at_31",
    "barons_team_at_31",
    "barons_enemy_at_31",
    "heralds_team_at_31",
    "heralds_enemy_at_31",
    "voidgrubs_team_at_31",
    "voidgrubs_enemy_at_31",
    "towers_team_at_31",
    "towers_enemy_at_31",
    "inhibs_team_at_31",
    "inhibs_enemy_at_31",
    "my_team",
    "enemy_team",
    "minutes_since_last_game",
    "game_number_in_session",
]

NEW_UPDATE_COLUMNS = [
    "team_kill_bounties_total",
    "teammates_bounties_total",
    "teammates_bounties_with_me",
    "teammates_bounties_without_me",
    "team_bounties_with_me",
    "team_bounties_without_me",
    "team_bounties_presence_pct",
    "team_kill_bounties_count",
    "teammates_bounties_with_me_count",
    "teammates_bounties_without_me_count",
    "team_objective_bounties_total",
    "team_bounties_total",
    "opp_kills_at_15",
    "opp_deaths_at_15",
    "opp_assists_at_15",
    "opp_kills_on_me_at_15",
    "opp_kills_on_teammates_at_15",
    "opp_kills_at_31",
    "opp_deaths_at_31",
    "opp_assists_at_31",
    "opp_kills_on_me_at_31",
    "opp_kills_on_teammates_at_31",
    "team_kills_at_31",
    "team_deaths_at_31",
    "top_gold_diff_at_31",
    "jungle_gold_diff_at_31",
    "mid_gold_diff_at_31",
    "bottom_gold_diff_at_31",
    "support_gold_diff_at_31",
]


def make_participant(
    participant_id,
    team_id,
    position,
    *,
    puuid=None,
    champion="Xayah",
    kills=5,
    deaths=2,
    assists=5,
    gold=12000,
    damage=24000,
):
    return {
        "participantId": participant_id,
        "puuid": puuid or f"puuid-{participant_id}",
        "teamId": team_id,
        "teamPosition": position,
        "individualPosition": position,
        "championName": champion,
        "win": team_id == 100,
        "kills": kills,
        "deaths": deaths,
        "assists": assists,
        "goldEarned": gold,
        "totalMinionsKilled": 180,
        "neutralMinionsKilled": 12,
        "totalDamageDealtToChampions": damage,
        "totalDamageTaken": 14000,
        "damageDealtToBuildings": 3000,
        "damageSelfMitigated": 9000,
        "totalTimeCCDealt": 25,
        "timeCCingOthers": 20,
        "visionScore": 30,
        "visionWardsBoughtInGame": 3,
        "wardsKilled": 4,
        "wardsPlaced": 12,
        "firstBloodKill": False,
        "firstBloodAssist": False,
        "firstTowerKill": False,
        "firstTowerAssist": False,
        "summoner1Id": 4,
        "summoner2Id": 7,
        "item0": 3031,
        "item1": 6672,
        "item2": 0,
        "item3": 0,
        "item4": 0,
        "item5": 0,
        "item6": 3340,
        "item7": 0,
        "challenges": {
            "soloKills": 1,
            "turretPlatesTaken": 4,
        },
        "perks": {
            "styles": [
                {
                    "selections": [
                        {"perk": 8005},
                    ]
                }
            ]
        },
    }


def make_match_payload(match_id="EUW1_SCHEMA"):
    positions = ["TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"]
    participants = []
    for index, position in enumerate(positions, start=1):
        participants.append(
            make_participant(
                index,
                100,
                position,
                puuid="me-puuid" if index == 4 else None,
                champion="Xayah" if index == 4 else f"Ally{index}",
            )
        )
    for index, position in enumerate(positions, start=6):
        participants.append(
            make_participant(index, 200, position, champion=f"Enemy{index}")
        )

    info = {
        "gameStartTimestamp": 1797818400000,
        "gameCreation": 1797818400000,
        "gameDuration": 2100,
        "gameVersion": "16.24.1.1234",
        "gameMode": "CLASSIC",
        "queueId": 420,
        "gameEndedInEarlySurrender": False,
        "participants": participants,
    }
    return {"metadata": {"matchId": match_id}, "info": info}


def make_timeline_payload(duration_sec=2100):
    frames = [
        {
            "timestamp": minute * 60000,
            "participantFrames": {},
            "events": [],
        }
        for minute in range(duration_sec // 60 + 2)
    ]
    return {"info": {"frameInterval": 60000, "frames": frames}}


class ExportSchemaContractTests(unittest.TestCase):
    def test_shared_row_builder_produces_canonical_columns_in_order(self):
        row = main_date_range.build_match_row(
            "EUW1_SCHEMA",
            make_match_payload(),
            make_timeline_payload(),
            "me-puuid",
            ITEM_PRICES,
            {8005: "Conqueror"},
        )
        self.assertIsNotNone(row)
        rows = main_date_range.calculate_tilt_metrics([row])
        columns = list(pd.DataFrame(rows).columns)
        self.assertEqual(columns, EXPECTED_MATCH_COLUMNS)

    def test_count_and_date_range_exporters_share_row_builder(self):
        self.assertIs(main_mod.build_match_row, main_date_range.build_match_row)
        self.assertIs(
            main_mod.calculate_tilt_metrics,
            main_date_range.calculate_tilt_metrics,
        )
        self.assertIs(
            main_mod.parse_timeline_extended,
            main_date_range.parse_timeline_extended,
        )
        self.assertIs(main_mod.save_match_export, main_date_range.save_match_export)
        self.assertIs(
            main_mod.resolve_account_identity,
            main_date_range.resolve_account_identity,
        )

    def test_count_exporter_writes_all_canonical_columns(self):
        match_data = make_match_payload()
        timeline_data = make_timeline_payload()

        class FakeLimiter:
            def __init__(self, *args, **kwargs):
                self.downloaded_matches = 0

        class FakeClient:
            item_prices = ITEM_PRICES
            runes_map = {8005: "Conqueror"}

        def fake_cached_json(client, url, cache_path):
            if url.endswith("/timeline"):
                return timeline_data
            return match_data

        with tempfile.TemporaryDirectory() as tmp:
            old_cwd = os.getcwd()
            os.chdir(tmp)
            try:
                argv = [
                    "main.py",
                    "--api-key",
                    "RGAPI-test",
                    "--riot-id",
                    "Tester#1234",
                    "-n",
                    "1",
                    "-q",
                    "solo",
                    "--output",
                    "schema_test",
                    "--non-interactive",
                ]
                patches = [
                    mock.patch.object(main_mod, "RiotRateLimiter", FakeLimiter),
                    mock.patch.object(
                        main_mod,
                        "RiotApiClient",
                        lambda api_key, limiter: FakeClient(),
                    ),
                    mock.patch.object(
                        main_mod,
                        "resolve_account_identity",
                        lambda *args, **kwargs: ("me-puuid", "europe"),
                    ),
                    mock.patch.object(
                        main_mod,
                        "iter_match_ids_with_fallback",
                        lambda *args, **kwargs: iter(["EUW1_SCHEMA"]),
                    ),
                    mock.patch.object(
                        main_mod, "get_cached_json", fake_cached_json
                    ),
                    mock.patch.object(sys, "argv", argv),
                ]
                for patcher in patches:
                    patcher.start()
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        main_mod.main()
                finally:
                    for patcher in reversed(patches):
                        patcher.stop()

                csv_files = list(
                    (Path(tmp) / "exports").glob("schema_test*.csv")
                )
                self.assertEqual(len(csv_files), 1)
                df = pd.read_csv(csv_files[0])
                self.assertEqual(list(df.columns), EXPECTED_MATCH_COLUMNS)
            finally:
                os.chdir(old_cwd)

    def test_new_update_columns_are_known_to_dashboard(self):
        for column in NEW_UPDATE_COLUMNS:
            with self.subTest(column=column):
                self.assertIn(column, dashboard_app.NUMERIC_COLUMNS)

    def test_dashboard_reads_and_merges_full_and_legacy_schemas(self):
        row = main_date_range.build_match_row(
            "EUW1_SCHEMA",
            make_match_payload(),
            make_timeline_payload(),
            "me-puuid",
            ITEM_PRICES,
            {8005: "Conqueror"},
        )
        full_rows = main_date_range.calculate_tilt_metrics([row])
        full_df = pd.DataFrame(full_rows)
        legacy_columns = [
            c for c in EXPECTED_MATCH_COLUMNS if c not in NEW_UPDATE_COLUMNS
        ]
        legacy_df = full_df[legacy_columns].copy()
        legacy_df["match_id"] = "EUW1_LEGACY"

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            full_path = tmp_path / "full.csv"
            legacy_path = tmp_path / "legacy.csv"
            full_df.to_csv(full_path, index=False)
            legacy_df.to_csv(legacy_path, index=False)

            with warnings.catch_warnings():
                warnings.simplefilter("ignore", pd.errors.PerformanceWarning)
                full_read = dashboard_app.read_csv_file(full_path)
                legacy_read = dashboard_app.read_csv_file(legacy_path)

            self.assertTrue(set(EXPECTED_MATCH_COLUMNS) <= set(full_read.columns))
            for column in NEW_UPDATE_COLUMNS:
                self.assertIn(column, full_read.columns)
                self.assertTrue(
                    pd.api.types.is_numeric_dtype(full_read[column]),
                    f"{column} should be numeric in dashboard store",
                )

            with warnings.catch_warnings():
                warnings.simplefilter("ignore", pd.errors.PerformanceWarning)
                combined = dashboard_app.combine_frames([legacy_read, full_read])
            self.assertEqual(set(combined["match_id"]), {"EUW1_LEGACY", "EUW1_SCHEMA"})
            self.assertTrue(set(EXPECTED_MATCH_COLUMNS) <= set(combined.columns))


if __name__ == "__main__":
    unittest.main()
