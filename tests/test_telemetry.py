"""Tests for the new telemetry metrics, exporter schema and dashboard compat."""

from __future__ import annotations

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
import main_date_range
from match_core.exporter import build_match_row, calculate_tilt_metrics
from match_core.schema import (
    BOOL_COLUMNS,
    EXPORT_COLUMNS,
    NUMERIC_COLUMNS,
)
from match_core.timeline import classify_sr_zone, parse_timeline_extended

ITEM_PRICES = {
    3031: {"name": "Infinity Edge", "gold": 3400, "is_completed": True},
    1001: {"name": "Boots", "gold": 300, "is_completed": False},
}


def make_frames(duration_min=20):
    return [
        {
            "timestamp": minute * 60000,
            "participantFrames": {},
            "events": [],
        }
        for minute in range(duration_min + 1)
    ]


def run_parser(
    frames,
    events=None,
    *,
    my_pid=1,
    my_team_id=100,
    opp_pid=6,
    role_to_pids=None,
    my_role=None,
    is_sr=True,
    duration=2100,
    total_time_spent_dead=None,
):
    if events:
        for event in events:
            idx = min(
                len(frames) - 1,
                max(0, int(event.get("timestamp", 0) // 60000)),
            )
            frames[idx]["events"].append(event)
    if my_team_id == 100:
        my_team_pids = {1, 2, 3, 4, 5}
        enemy_team_pids = {6, 7, 8, 9, 10}
    else:
        my_team_pids = {6, 7, 8, 9, 10}
        enemy_team_pids = {1, 2, 3, 4, 5}
    return parse_timeline_extended(
        {"info": {"frameInterval": 60000, "frames": frames}},
        my_pid,
        opp_pid,
        None,
        my_team_pids,
        enemy_team_pids,
        role_to_pids or {},
        duration,
        ITEM_PRICES,
        my_team_id=my_team_id,
        my_role=my_role,
        is_sr=is_sr,
        total_time_spent_dead=total_time_spent_dead,
    )


class ZoneClassificationTests(unittest.TestCase):
    def test_sr_zones(self):
        self.assertEqual(classify_sr_zone(1000, 1000), "BLUE_BASE")
        self.assertEqual(classify_sr_zone(3000, 3000), "BLUE_BASE")
        self.assertEqual(classify_sr_zone(13000, 13000), "RED_BASE")
        self.assertEqual(classify_sr_zone(2000, 8000), "TOP")
        self.assertEqual(classify_sr_zone(8000, 2000), "BOT")
        self.assertEqual(classify_sr_zone(7500, 7500), "MID")
        self.assertEqual(classify_sr_zone(10000, 5000), "RIVER")
        self.assertEqual(classify_sr_zone(4000, 6000), "JUNGLE")
        self.assertIsNone(classify_sr_zone(None, 1000))


class LanePresenceTests(unittest.TestCase):
    def build_lane_frames(self):
        frames = make_frames(16)
        role_to_pids = {
            "TOP": {"my": 1, "opp": 6},
            "JUNGLE": {"my": 2, "opp": 7},
            "MID": {"my": 3, "opp": 8},
            "BOTTOM": {"my": 4, "opp": 9},
            "SUPPORT": {"my": 5, "opp": 10},
        }
        for minute in range(2, 15):
            pf = frames[minute]["participantFrames"]
            # Laners stay on their lanes.
            pf["1"] = {"position": {"x": 2000, "y": 8000}}
            pf["3"] = {"position": {"x": 7500, "y": 7500}}
            pf["4"] = {"position": {"x": 8000, "y": 2000}}
            pf["6"] = {"position": {"x": 2000, "y": 8000}}
            pf["8"] = {"position": {"x": 7500, "y": 7500}}
            pf["9"] = {"position": {"x": 8000, "y": 2000}}
            # Ally JG: 6 frames bot, 7 frames top.
            pf["2"] = {
                "position": (
                    {"x": 8000, "y": 2000}
                    if minute <= 7
                    else {"x": 2000, "y": 8000}
                )
            }
            # Enemy JG: river point within 2500 of mid laner -> MID presence.
            pf["7"] = {"position": {"x": 5500, "y": 7500}}
            # Ally SUP: 6 frames bot, 7 frames mid (roam).
            pf["5"] = {
                "position": (
                    {"x": 9000, "y": 2500}
                    if minute <= 7
                    else {"x": 7500, "y": 7500}
                )
            }
            # Enemy SUP sits in base -> no lane presence.
            pf["10"] = {"position": {"x": 1000, "y": 1000}}
        return frames, role_to_pids

    def test_presence_and_event_kills(self):
        frames, role_to_pids = self.build_lane_frames()
        events = [
            {
                "type": "CHAMPION_KILL",
                "timestamp": 300000,
                "killerId": 2,
                "victimId": 9,
                "assistingParticipantIds": [4],
                "position": {"x": 8000, "y": 2000},
            },
            {
                "type": "CHAMPION_KILL",
                "timestamp": 400000,
                "killerId": 7,
                "victimId": 4,
                "assistingParticipantIds": [10],
                "position": {"x": 8000, "y": 2000},
            },
            {
                "type": "CHAMPION_KILL",
                "timestamp": 500000,
                "killerId": 2,
                "victimId": 6,
                "assistingParticipantIds": [],
                "position": {"x": 2000, "y": 8000},
            },
            {
                "type": "CHAMPION_KILL",
                "timestamp": 600000,
                "killerId": 5,
                "victimId": 9,
                "assistingParticipantIds": [],
                "position": {"x": 8000, "y": 2000},
            },
            {
                "type": "CHAMPION_KILL",
                "timestamp": 950000,
                "killerId": 2,
                "victimId": 9,
                "assistingParticipantIds": [],
                "position": {"x": 8000, "y": 2000},
            },
        ]
        stats = run_parser(
            frames,
            events,
            my_pid=4,
            my_role="BOTTOM",
            role_to_pids=role_to_pids,
        )
        self.assertEqual(stats["ally_jg_bot_presence_15_pct"], 46.15)
        self.assertEqual(stats["ally_jg_top_presence_15_pct"], 53.85)
        self.assertEqual(stats["ally_jg_mid_presence_15_pct"], 0.0)
        self.assertEqual(stats["enemy_jg_mid_presence_15_pct"], 100.0)
        self.assertEqual(stats["ally_sup_bot_presence_15_pct"], 46.15)
        self.assertEqual(stats["ally_sup_mid_presence_15_pct"], 53.85)
        self.assertEqual(stats["enemy_sup_bot_presence_15_pct"], 0.0)

        # 3 kills on my lane before 15:00; each actor participated in one.
        self.assertEqual(stats["ally_jg_my_lane_kp_15"], 1)
        self.assertEqual(stats["enemy_jg_my_lane_kp_15"], 1)
        self.assertEqual(stats["ally_sup_my_lane_kp_15"], 1)
        self.assertEqual(stats["enemy_sup_my_lane_kp_15"], 1)
        # my_lane presence mirrors the frame-based BOT presence exactly.
        self.assertEqual(
            stats["ally_jg_my_lane_presence_15_pct"],
            stats["ally_jg_bot_presence_15_pct"],
        )
        self.assertEqual(
            stats["enemy_jg_my_lane_presence_15_pct"],
            stats["enemy_jg_bot_presence_15_pct"],
        )
        self.assertEqual(
            stats["ally_sup_my_lane_presence_15_pct"],
            stats["ally_sup_bot_presence_15_pct"],
        )
        self.assertEqual(
            stats["enemy_sup_my_lane_presence_15_pct"],
            stats["enemy_sup_bot_presence_15_pct"],
        )
        self.assertEqual(
            stats["my_lane_support_balance_15_pct"],
            round(
                (
                    stats["ally_jg_bot_presence_15_pct"]
                    + stats["ally_sup_bot_presence_15_pct"]
                )
                - (
                    stats["enemy_jg_bot_presence_15_pct"]
                    + stats["enemy_sup_bot_presence_15_pct"]
                ),
                2,
            ),
        )

    def test_my_lane_presence_equals_lane_presence_for_all_laner_roles(self):
        cases = [
            ("TOP", 1, "top"),
            ("MID", 3, "mid"),
            ("BOTTOM", 4, "bot"),
        ]
        for role, my_pid, lane_key in cases:
            with self.subTest(role=role):
                frames, role_to_pids = self.build_lane_frames()
                stats = run_parser(
                    frames,
                    my_pid=my_pid,
                    my_role=role,
                    role_to_pids=role_to_pids,
                )
                for actor_key in (
                    "ally_jg",
                    "enemy_jg",
                    "ally_sup",
                    "enemy_sup",
                ):
                    self.assertEqual(
                        stats[f"{actor_key}_my_lane_presence_15_pct"],
                        stats[f"{actor_key}_{lane_key}_presence_15_pct"],
                    )
                self.assertEqual(
                    stats["my_lane_support_balance_15_pct"],
                    round(
                        (
                            stats[f"ally_jg_{lane_key}_presence_15_pct"]
                            + stats[f"ally_sup_{lane_key}_presence_15_pct"]
                        )
                        - (
                            stats[f"enemy_jg_{lane_key}_presence_15_pct"]
                            + stats[f"enemy_sup_{lane_key}_presence_15_pct"]
                        ),
                        2,
                    ),
                )

    def test_support_roam_and_jungle_pressure(self):
        frames, role_to_pids = self.build_lane_frames()
        sup_stats = run_parser(
            frames,
            my_pid=5,
            my_role="SUPPORT",
            role_to_pids=role_to_pids,
        )
        self.assertEqual(sup_stats["sup_roam_presence_15_pct"], 53.85)
        self.assertEqual(sup_stats["sup_mid_top_presence_15_pct"], 53.85)
        # sup_mid_top must match ally_sup_mid + ally_sup_top (same logic/denom).
        self.assertAlmostEqual(
            sup_stats["sup_mid_top_presence_15_pct"],
            sup_stats["ally_sup_mid_presence_15_pct"]
            + sup_stats["ally_sup_top_presence_15_pct"],
            places=2,
        )
        self.assertIsNone(sup_stats["jg_lane_pressure_15_pct"])
        self.assertIsNone(sup_stats["my_lane_support_balance_15_pct"])
        self.assertIsNone(sup_stats["ally_jg_my_lane_presence_15_pct"])

        frames, role_to_pids = self.build_lane_frames()
        jg_stats = run_parser(
            frames,
            my_pid=2,
            my_role="JUNGLE",
            role_to_pids=role_to_pids,
        )
        self.assertEqual(jg_stats["jg_lane_pressure_15_pct"], 100.0)
        self.assertIsNone(jg_stats["sup_roam_presence_15_pct"])
        self.assertIsNone(jg_stats["my_lane_support_balance_15_pct"])
        self.assertIsNone(jg_stats["ally_jg_my_lane_kp_15"])

    def test_support_bush_near_adc_is_not_roam(self):
        frames = make_frames(16)
        role_to_pids = {
            "TOP": {"my": 1, "opp": 6},
            "JUNGLE": {"my": 2, "opp": 7},
            "MID": {"my": 3, "opp": 8},
            "BOTTOM": {"my": 4, "opp": 9},
            "SUPPORT": {"my": 5, "opp": 10},
        }
        for minute in range(2, 15):
            pf = frames[minute]["participantFrames"]
            pf["1"] = {"position": {"x": 2000, "y": 8000}}
            pf["3"] = {"position": {"x": 7500, "y": 7500}}
            pf["4"] = {"position": {"x": 12012, "y": 7163}}
            pf["6"] = {"position": {"x": 2000, "y": 8000}}
            pf["8"] = {"position": {"x": 7500, "y": 7500}}
            pf["9"] = {"position": {"x": 8000, "y": 2000}}
            pf["2"] = {"position": {"x": 8000, "y": 2000}}
            pf["7"] = {"position": {"x": 4000, "y": 6000}}
            pf["10"] = {"position": {"x": 1000, "y": 1000}}
            # Support stands in the river bush near the ADC: zone RIVER,
            # but within 2500 of the BOT laner -> BOT presence, not roam.
            pf["5"] = {"position": {"x": 10094, "y": 6374}}
        stats = run_parser(
            frames,
            my_pid=5,
            my_role="SUPPORT",
            role_to_pids=role_to_pids,
        )
        self.assertEqual(stats["ally_sup_bot_presence_15_pct"], 100.0)
        self.assertEqual(stats["sup_roam_presence_15_pct"], 0.0)
        self.assertEqual(stats["sup_mid_top_presence_15_pct"], 0.0)

    def test_sup_mid_top_uses_proximity_and_same_denominator(self):
        frames = make_frames(16)
        role_to_pids = {
            "TOP": {"my": 1, "opp": 6},
            "JUNGLE": {"my": 2, "opp": 7},
            "MID": {"my": 3, "opp": 8},
            "BOTTOM": {"my": 4, "opp": 9},
            "SUPPORT": {"my": 5, "opp": 10},
        }
        for minute in range(2, 15):
            pf = frames[minute]["participantFrames"]
            pf["1"] = {"position": {"x": 2000, "y": 8000}}
            pf["3"] = {"position": {"x": 7500, "y": 7500}}
            pf["4"] = {"position": {"x": 8000, "y": 2000}}
            pf["6"] = {"position": {"x": 2000, "y": 8000}}
            pf["8"] = {"position": {"x": 7500, "y": 7500}}
            pf["9"] = {"position": {"x": 8000, "y": 2000}}
            pf["2"] = {"position": {"x": 8000, "y": 2000}}
            pf["7"] = {"position": {"x": 4000, "y": 6000}}
            pf["10"] = {"position": {"x": 1000, "y": 1000}}
            # RIVER point within 2500 of MID laner -> MID presence via proximity.
            pf["5"] = {"position": {"x": 5500, "y": 7500}}
        stats = run_parser(
            frames,
            my_pid=5,
            my_role="SUPPORT",
            role_to_pids=role_to_pids,
        )
        self.assertEqual(stats["ally_sup_mid_presence_15_pct"], 100.0)
        self.assertEqual(stats["sup_mid_top_presence_15_pct"], 100.0)
        self.assertEqual(stats["sup_roam_presence_15_pct"], 100.0)

    def test_non_sr_positional_metrics_are_none(self):
        frames, role_to_pids = self.build_lane_frames()
        stats = run_parser(
            frames,
            my_pid=4,
            my_role="BOTTOM",
            role_to_pids=role_to_pids,
            is_sr=False,
        )
        for key in (
            "ally_jg_bot_presence_15_pct",
            "ally_jg_my_lane_presence_15_pct",
            "my_lane_support_balance_15_pct",
            "sup_roam_presence_15_pct",
            "jg_lane_pressure_15_pct",
            "enemy_half_presence_after_15_pct",
            "avg_dist_to_nearest_ally_after_15",
            "recalls_estimated_count",
            "first_dragon_presence",
            "first_voidgrubs_presence",
        ):
            self.assertIsNone(stats[key], key)


class ProcessMetricTests(unittest.TestCase):
    def test_short_early_death_uses_proportional_overlap(self):
        frames = make_frames(10)
        for minute, frame in enumerate(frames):
            frame["participantFrames"]["1"] = {"level": 3}
            frame["participantFrames"]["6"] = {
                "minionsKilled": minute * 5,
                "jungleMinionsKilled": 0,
                "totalGold": minute * 400,
            }
        events = [
            {
                "type": "CHAMPION_KILL",
                "timestamp": 150000,
                "killerId": 6,
                "victimId": 1,
                "assistingParticipantIds": [],
            },
        ]
        # 12s death inside the 60s interval [120000, 180000] -> 20% overlap.
        stats = run_parser(
            frames,
            events,
            my_pid=1,
            opp_pid=6,
            total_time_spent_dead=12,
        )
        self.assertEqual(stats["opp_cs_during_my_deaths"], 1.0)
        self.assertEqual(stats["opp_gold_during_my_deaths"], 80.0)

    def test_opp_cs_gold_during_deaths_dedupes_overlapping_deaths(self):
        frames = make_frames(10)
        for minute, frame in enumerate(frames):
            frame["participantFrames"]["1"] = {"level": 3}
            frame["participantFrames"]["6"] = {
                "minionsKilled": minute * 5,
                "jungleMinionsKilled": 0,
                "totalGold": minute * 400,
            }
        events = [
            {
                "type": "CHAMPION_KILL",
                "timestamp": 150000,
                "killerId": 6,
                "victimId": 1,
                "assistingParticipantIds": [],
            },
            {
                "type": "CHAMPION_KILL",
                "timestamp": 160000,
                "killerId": 6,
                "victimId": 1,
                "assistingParticipantIds": [],
            },
        ]
        # Two 12s deaths overlap: union [150000, 172000] = 22s of 60s.
        stats = run_parser(
            frames,
            events,
            my_pid=1,
            opp_pid=6,
            total_time_spent_dead=24,
        )
        self.assertEqual(stats["opp_cs_during_my_deaths"], 1.8)
        self.assertEqual(stats["opp_gold_during_my_deaths"], 146.7)

    def test_hoarding_and_enemy_half_presence(self):
        frames = make_frames(25)
        for minute, frame in enumerate(frames):
            pf = frame["participantFrames"]
            pf["1"] = {
                "currentGold": 1500 if 5 <= minute <= 11 else 1000,
                "position": (
                    {"x": 10000, "y": 6000}
                    if minute in (16, 17)
                    else {"x": 5000, "y": 5000}
                ),
            }
            pf["2"] = {"position": {"x": 5000, "y": 5000}}
        stats = run_parser(frames, my_pid=1, opp_pid=6)
        # 7 of 21 frames (5..25m) have >= 1400 gold.
        self.assertEqual(stats["hoarding_1400g_minutes_pct"], 33.33)
        # 2 of 10 frames after 15:00 are on the enemy half (x+y > 14870).
        self.assertEqual(stats["enemy_half_presence_after_15_pct"], 20.0)
        self.assertEqual(stats["avg_dist_to_nearest_ally_after_15"], 1019.8)

    def test_first_dragon_presence_states(self):
        def dragon_event(killer_id=6, assists=None):
            return {
                "type": "ELITE_MONSTER_KILL",
                "timestamp": 400000,
                "monsterType": "DRAGON",
                "killerId": killer_id,
                "assistingParticipantIds": assists or [],
                "position": {"x": 10000, "y": 5000},
            }

        frames = make_frames(10)
        frames[7]["participantFrames"]["1"] = {
            "position": {"x": 10000, "y": 5000}
        }
        stats = run_parser(
            frames, [dragon_event(killer_id=1)], my_pid=1, opp_pid=6
        )
        self.assertTrue(stats["first_dragon_presence"])

        frames = make_frames(10)
        frames[7]["participantFrames"]["1"] = {
            "position": {"x": 10000, "y": 5000}
        }
        stats = run_parser(
            frames, [dragon_event(killer_id=6)], my_pid=1, opp_pid=6
        )
        self.assertTrue(stats["first_dragon_presence"])

        frames = make_frames(10)
        frames[7]["participantFrames"]["1"] = {
            "position": {"x": 1000, "y": 1000}
        }
        stats = run_parser(
            frames, [dragon_event(killer_id=6)], my_pid=1, opp_pid=6
        )
        self.assertFalse(stats["first_dragon_presence"])

        stats = run_parser(make_frames(10), [], my_pid=1, opp_pid=6)
        self.assertIsNone(stats["first_dragon_presence"])
        self.assertIsNone(stats["first_voidgrubs_presence"])


def make_participant(pid, team_id, position, *, puuid=None, challenges=None):
    return {
        "participantId": pid,
        "puuid": puuid or f"puuid-{pid}",
        "teamId": team_id,
        "teamPosition": position,
        "individualPosition": position,
        "championName": f"Champ{pid}",
        "win": team_id == 100,
        "kills": 5,
        "deaths": 2,
        "assists": 5,
        "goldEarned": 12000,
        "totalMinionsKilled": 180,
        "neutralMinionsKilled": 12,
        "totalDamageDealtToChampions": 24000,
        "totalDamageTaken": 14000,
        "damageDealtToBuildings": 3000,
        "damageSelfMitigated": 9000,
        "totalTimeCCDealt": 25,
        "timeCCingOthers": 20,
        "visionScore": 30,
        "visionWardsBoughtInGame": 3,
        "wardsKilled": 4,
        "wardsPlaced": 12,
        "totalTimeSpentDead": 120,
        "summoner1Id": 4,
        "summoner2Id": 7,
        "item0": 3031,
        "item1": 0,
        "item2": 0,
        "item3": 0,
        "item4": 0,
        "item5": 0,
        "item6": 3340,
        "item7": 0,
        "challenges": challenges or {},
        "perks": {"styles": [{"selections": [{"perk": 8005}]}]},
    }


def make_match_payload(queue_id=420):
    positions = ["TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"]
    participants = []
    for index, position in enumerate(positions, start=1):
        challenges = {}
        if index == 4:
            challenges = {
                "hadAfkTeammate": True,
                "laneMinionsFirst10Minutes": 93,
                "jungleCsBefore10Minutes": 0,
                "enemyJungleMonsterKills": 1,
                "scuttleCrabKills": 2,
                "maxCsAdvantageOnLaneOpponent": 23,
                "maxLevelLeadLaneOpponent": 2,
                "earlyLaningPhaseGoldExpAdvantage": 1,
                "laningPhaseGoldExpAdvantage": 0,
                "effectiveHealAndShielding": 500,
                "saveAllyFromDeath": 1,
                "immobilizeAndKillWithAlly": 2,
                "controlWardTimeCoverageInRiverOrEnemyHalf": 0.8607,
                "visionScoreAdvantageLaneOpponent": 0.64,
                "dodgeSkillShotsSmallWindow": 3,
                "landSkillShotsEarlyGame": 10,
                "outnumberedKills": 1,
                "killsOnOtherLanesEarlyJungleAsLaner": 1,
                "epicMonsterSteals": 0,
            }
        participants.append(
            make_participant(
                index,
                100,
                position,
                puuid="me-puuid" if index == 4 else None,
                challenges=challenges,
            )
        )
    for index, position in enumerate(positions, start=6):
        participants.append(
            make_participant(index, 200, position)
        )
    return {
        "metadata": {"matchId": "EUW1_TELEMETRY"},
        "info": {
            "gameStartTimestamp": 1797818400000,
            "gameCreation": 1797818400000,
            "gameDuration": 2100,
            "gameVersion": "16.24.1.1234",
            "gameMode": "CLASSIC",
            "queueId": queue_id,
            "gameEndedInEarlySurrender": False,
            "participants": participants,
        },
    }


def make_timeline_payload(duration_sec=2100):
    frames = make_frames(duration_sec // 60 + 2)
    for frame in frames:
        pf = frame["participantFrames"]
        for pid in range(1, 11):
            pf[str(pid)] = {
                "position": {"x": 7500, "y": 7500},
                "currentGold": 500,
                "totalGold": 500,
                "minionsKilled": 0,
                "jungleMinionsKilled": 0,
            }
    return {"info": {"frameInterval": 60000, "frames": frames}}


class ExporterTelemetryTests(unittest.TestCase):
    def test_challenges_and_process_columns_in_row(self):
        row = build_match_row(
            "EUW1_TELEMETRY",
            make_match_payload(),
            make_timeline_payload(),
            "me-puuid",
            ITEM_PRICES,
            {8005: "Conqueror"},
        )
        self.assertIsNotNone(row)
        self.assertEqual(row["had_afk_teammate"], True)
        self.assertEqual(row["lane_minions_first_10m"], 93)
        self.assertEqual(row["control_ward_river_enemy_half_pct"], 86.07)
        self.assertEqual(row["vision_score_adv_lane_opp"], 0.64)
        self.assertEqual(row["effective_heal_and_shielding"], 500.0)
        self.assertEqual(row["dead_time_seconds"], 120)
        self.assertEqual(row["dead_time_pct"], round(120 / 2100 * 100, 2))
        self.assertEqual(row["hoarding_1400g_minutes_pct"], 0.0)
        self.assertEqual(row["first_dragon_presence"], None)
        self.assertEqual(row["first_voidgrubs_presence"], None)
        self.assertEqual(len(row), len(EXPORT_COLUMNS) - 2)

    def test_missing_challenges_become_none(self):
        payload = make_match_payload()
        for participant in payload["info"]["participants"]:
            participant["challenges"] = {}
        row = build_match_row(
            "EUW1_TELEMETRY",
            payload,
            make_timeline_payload(),
            "me-puuid",
            ITEM_PRICES,
            {8005: "Conqueror"},
        )
        self.assertIsNone(row["had_afk_teammate"])
        self.assertIsNone(row["lane_minions_first_10m"])
        self.assertIsNone(row["control_ward_river_enemy_half_pct"])

    def test_missing_keys_in_nonempty_challenges_default_to_zero_false(self):
        payload = make_match_payload()
        for participant in payload["info"]["participants"]:
            if participant["puuid"] == "me-puuid":
                # Riot omits zero-valued keys, but the challenges dict exists.
                participant["challenges"] = {"someOtherChallenge": 1}
        row = build_match_row(
            "EUW1_TELEMETRY",
            payload,
            make_timeline_payload(),
            "me-puuid",
            ITEM_PRICES,
            {8005: "Conqueror"},
        )
        self.assertIs(row["had_afk_teammate"], False)
        self.assertEqual(row["control_ward_river_enemy_half_pct"], 0.0)
        self.assertEqual(row["kills_on_laners_early_jg"], 0)
        self.assertEqual(row["kills_on_other_lanes_early"], 0)
        self.assertEqual(row["effective_heal_and_shielding"], 0.0)
        self.assertEqual(row["vision_score_adv_lane_opp"], 0.0)

    def test_float_challenge_metrics_are_rounded(self):
        payload = make_match_payload()
        for participant in payload["info"]["participants"]:
            if participant["puuid"] == "me-puuid":
                participant["challenges"] = {
                    "effectiveHealAndShielding": 1712.01904296875,
                    "visionScoreAdvantageLaneOpponent": 0.11396205425262451,
                    "controlWardTimeCoverageInRiverOrEnemyHalf": 0.8607037901450086,
                }
        row = build_match_row(
            "EUW1_TELEMETRY",
            payload,
            make_timeline_payload(),
            "me-puuid",
            ITEM_PRICES,
            {8005: "Conqueror"},
        )
        self.assertEqual(row["effective_heal_and_shielding"], 1712.0)
        self.assertEqual(row["vision_score_adv_lane_opp"], 0.114)
        self.assertEqual(row["control_ward_river_enemy_half_pct"], 86.07)

    def test_non_sr_positional_metrics_are_none_in_row(self):
        row = build_match_row(
            "EUW1_ARAM",
            make_match_payload(queue_id=450),
            make_timeline_payload(),
            "me-puuid",
            ITEM_PRICES,
            {8005: "Conqueror"},
        )
        self.assertIsNone(row["ally_jg_bot_presence_15_pct"])
        self.assertIsNone(row["my_lane_support_balance_15_pct"])
        self.assertIsNone(row["sup_roam_presence_15_pct"])
        self.assertIsNone(row["jg_lane_pressure_15_pct"])
        self.assertIsNone(row["enemy_half_presence_after_15_pct"])
        self.assertIsNone(row["avg_dist_to_nearest_ally_after_15"])
        self.assertIsNone(row["recalls_estimated_count"])
        self.assertIsNone(row["first_dragon_presence"])
        # Non-positional metrics still work.
        self.assertEqual(row["lane_minions_first_10m"], 93)
        self.assertEqual(row["dead_time_seconds"], 120)

    def test_new_columns_registered_in_schema_lists(self):
        for column in EXPORT_COLUMNS:
            if column in (
                "had_afk_teammate",
                "first_dragon_presence",
                "first_voidgrubs_presence",
            ):
                continue
            if column in (
                "ally_jg_top_presence_15_pct",
                "dead_time_pct",
                "control_ward_river_enemy_half_pct",
            ):
                self.assertIn(column, NUMERIC_COLUMNS)
        self.assertIn("had_afk_teammate", BOOL_COLUMNS)
        self.assertIn("dead_time_pct", NUMERIC_COLUMNS)
        self.assertIn("control_ward_river_enemy_half_pct", NUMERIC_COLUMNS)

    def test_main_date_range_csv_has_no_cpi_or_score_columns(self):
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
                    "main_date_range.py",
                    "--api-key",
                    "RGAPI-test",
                    "--riot-id",
                    "Tester#1234",
                    "--start-date",
                    "2026-12-20",
                    "--end-date",
                    "2026-12-21",
                    "--queue",
                    "solo",
                    "--output",
                    "telemetry_export",
                    "--non-interactive",
                ]
                patches = [
                    mock.patch.object(
                        main_date_range, "RiotRateLimiter", FakeLimiter
                    ),
                    mock.patch.object(
                        main_date_range,
                        "RiotApiClient",
                        lambda api_key, limiter: FakeClient(),
                    ),
                    mock.patch.object(
                        main_date_range,
                        "resolve_account_identity",
                        lambda *args, **kwargs: ("me-puuid", "europe"),
                    ),
                    mock.patch.object(
                        main_date_range,
                        "iter_match_ids_with_fallback",
                        lambda *args, **kwargs: iter(["EUW1_TELEMETRY"]),
                    ),
                    mock.patch.object(
                        main_date_range,
                        "get_cached_json",
                        fake_cached_json,
                    ),
                    mock.patch.object(sys, "argv", argv),
                ]
                for patcher in patches:
                    patcher.start()
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        main_date_range.main()
                finally:
                    for patcher in reversed(patches):
                        patcher.stop()

                csv_files = list(
                    (Path(tmp) / "exports").glob("telemetry_export*.csv")
                )
                self.assertEqual(len(csv_files), 1)
                df = pd.read_csv(csv_files[0])
                columns = list(df.columns)
                self.assertEqual(columns, EXPORT_COLUMNS)
                forbidden = {
                    "cpi",
                    "score",
                    "L",
                    "E",
                    "C",
                    "D",
                    "O",
                }
                self.assertFalse(
                    [c for c in columns if c.lower().startswith("cpi")]
                )
                self.assertFalse([c for c in columns if c in forbidden])
                self.assertNotIn("cpi_laning", columns)
                self.assertNotIn("cpi_combat", columns)
                # Telemetry columns are present.
                self.assertIn("my_lane_support_balance_15_pct", columns)
                self.assertIn("control_ward_river_enemy_half_pct", columns)
                self.assertIn("dead_time_pct", columns)
            finally:
                os.chdir(old_cwd)


class DashboardTelemetryCompatTests(unittest.TestCase):
    def test_dashboard_reads_new_and_old_csv(self):
        row = build_match_row(
            "EUW1_TELEMETRY",
            make_match_payload(),
            make_timeline_payload(),
            "me-puuid",
            ITEM_PRICES,
            {8005: "Conqueror"},
        )
        new_df = pd.DataFrame(calculate_tilt_metrics([row]))
        old_columns = [
            c
            for c in EXPORT_COLUMNS
            if c
            not in {
                "my_lane_support_balance_15_pct",
                "control_ward_river_enemy_half_pct",
                "dead_time_pct",
                "had_afk_teammate",
                "first_dragon_presence",
                "first_voidgrubs_presence",
            }
        ]
        old_df = new_df[old_columns].copy()
        old_df["match_id"] = "EUW1_OLD"

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            exports = tmp_path / "exports"
            exports.mkdir()
            params = tmp_path / "params.txt"
            params.write_text(
                "api_key=RGAPI-test\nriot_id=Tester#1234\n"
                "count=20\nqueue=solo\nfetch_mode=count\n",
                encoding="utf-8",
            )
            new_df.to_csv(exports / "stats_tester_1234_new.csv", index=False)
            old_df.to_csv(exports / "stats_tester_1234_old.csv", index=False)

            with mock.patch.object(
                dashboard_app, "load_ddragon_json", lambda *a, **k: {}
            ):
                app = dashboard_app.create_app(
                    exports_dir=exports, params_file=params
                )
                app.config["TESTING"] = True
                client = app.test_client()
                new_resp = client.get(
                    "/api/data?dataset=stats_tester_1234_new.csv"
                )
                old_resp = client.get(
                    "/api/data?dataset=stats_tester_1234_old.csv"
                )

            self.assertEqual(new_resp.status_code, 200)
            self.assertEqual(old_resp.status_code, 200)
            new_record = new_resp.get_json()["matches"][0]
            old_record = old_resp.get_json()["matches"][0]
            self.assertEqual(new_record["control_ward_river_enemy_half_pct"], 86.07)
            self.assertEqual(new_record["dead_time_pct"], round(120 / 2100 * 100, 2))
            self.assertTrue(new_record["had_afk_teammate"])
            self.assertIsNone(new_record["first_dragon_presence"])
            self.assertEqual(old_record["match_id"], "EUW1_OLD")
            self.assertNotIn("dead_time_pct", old_record)
            self.assertNotIn("control_ward_river_enemy_half_pct", old_record)

    def test_store_parses_tristate_and_numeric_columns(self):
        row = build_match_row(
            "EUW1_TELEMETRY",
            make_match_payload(),
            make_timeline_payload(),
            "me-puuid",
            ITEM_PRICES,
            {8005: "Conqueror"},
        )
        df = pd.DataFrame(calculate_tilt_metrics([row]))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "new.csv"
            df.to_csv(path, index=False)
            read = dashboard_app.read_csv_file(path)
        self.assertIn("dead_time_pct", read.columns)
        self.assertTrue(pd.api.types.is_numeric_dtype(read["dead_time_pct"]))
        self.assertTrue(
            pd.api.types.is_numeric_dtype(
                read["control_ward_river_enemy_half_pct"]
            )
        )
        self.assertIn("had_afk_teammate", read.columns)
        self.assertTrue(bool(read["had_afk_teammate"].iloc[0]))
        self.assertIsNone(read["first_dragon_presence"].iloc[0])


if __name__ == "__main__":
    unittest.main()
