"""Unit tests for main_date_range.py key logic (stdlib unittest)."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

from main_date_range import (
    iter_match_ids_with_fallback,
    parse_timeline_extended,
    resolve_account_identity,
)

ITEM_PRICES = {
    3031: {"name": "Infinity Edge", "gold": 3400, "is_completed": True},
    1001: {"name": "Boots", "gold": 300, "is_completed": False},
}


def build_timeline_from_frames(frames):
    return {"info": {"frameInterval": 60000, "frames": frames}}


def build_minute_timeline(events, duration_sec=2100, timestamp_overrides=None):
    """Build a Timeline-v5 payload with one frame per minute."""
    timestamp_overrides = timestamp_overrides or {}
    frames = []
    for minute in range(duration_sec // 60 + 2):
        frame_ts = timestamp_overrides.get(
            minute, minute * 60000
        )
        frames.append(
            {
                "timestamp": frame_ts,
                "participantFrames": {},
                "events": [],
            }
        )
    for event in events:
        idx = min(
            len(frames) - 1,
            max(0, int(event.get("timestamp", 0) // 60000)),
        )
        frames[idx]["events"].append(event)
    return build_timeline_from_frames(frames)


def run_parser(events, *, my_pid=1, my_team_id=100, opp_pid=6, duration=2100, role_to_pids=None):
    if my_team_id == 100:
        my_team_pids = {1, 2, 3, 4, 5}
        enemy_team_pids = {6, 7, 8, 9, 10}
    else:
        my_team_pids = {6, 7, 8, 9, 10}
        enemy_team_pids = {1, 2, 3, 4, 5}

    return parse_timeline_extended(
        build_minute_timeline(events, duration_sec=duration),
        my_pid,
        opp_pid,
        None,
        my_team_pids,
        enemy_team_pids,
        role_to_pids or {},
        duration,
        ITEM_PRICES,
        my_team_id=my_team_id,
    )


class FrameSelectionTests(unittest.TestCase):
    def test_nearest_frames_are_selected_when_timestamps_drift(self):
        timestamps = {minute: minute * 60000 for minute in range(38)}
        timestamps[15] = 900025
        timestamps[31] = 1860025

        timeline = build_minute_timeline(
            [], duration_sec=2100, timestamp_overrides=timestamps
        )
        frames = timeline["info"]["frames"]

        def set_gold(minute, my_gold, opp_gold):
            frames[minute]["participantFrames"] = {
                "1": {"totalGold": my_gold, "minionsKilled": minute},
                "6": {"totalGold": opp_gold, "minionsKilled": minute},
            }

        # 14th/30th minute values that must NOT be picked.
        set_gold(14, 1000, 9999)
        set_gold(30, 2000, 8888)
        # Real 15th/31st minute frames (slightly after the nominal ts).
        set_gold(15, 1500, 1200)
        set_gold(31, 3100, 3000)

        stats = parse_timeline_extended(
            timeline,
            1,
            6,
            None,
            {1, 2, 3, 4, 5},
            {6, 7, 8, 9, 10},
            {},
            2100,
            ITEM_PRICES,
            my_team_id=100,
        )

        self.assertTrue(stats["reached_31m"])
        self.assertEqual(stats["gold_diff_at_15"], 300)
        self.assertEqual(stats["cs_diff_at_15"], 0)
        self.assertEqual(stats["gold_at_31"], 3100)
        self.assertEqual(stats["gold_diff_at_31"], 100)
        self.assertEqual(stats["cs_diff_at_31"], 0)

    def test_reached_31m_requires_an_existing_frame_near_31m(self):
        # Timeline is truncated at 30:00 although game duration says 35:00.
        frames = [
            {"timestamp": minute * 60000, "participantFrames": {}, "events": []}
            for minute in range(31)
        ]
        stats = parse_timeline_extended(
            build_timeline_from_frames(frames),
            1,
            6,
            None,
            {1, 2, 3, 4, 5},
            {6, 7, 8, 9, 10},
            {},
            2100,
            ITEM_PRICES,
            my_team_id=100,
        )
        self.assertFalse(stats["reached_31m"])
        self.assertIsNone(stats["gold_at_31"])


class TeamBountyTests(unittest.TestCase):
    def test_cluster_bounties_and_objective_separation(self):
        events = [
            # My own shutdown kill.
            {
                "type": "CHAMPION_KILL",
                "timestamp": 200000,
                "killerId": 1,
                "victimId": 6,
                "assistingParticipantIds": [],
                "position": {"x": 5000, "y": 5000},
                "shutdownBounty": 500,
            },
            # Teammate kill with my assist.
            {
                "type": "CHAMPION_KILL",
                "timestamp": 400000,
                "killerId": 2,
                "victimId": 7,
                "assistingParticipantIds": [1],
                "position": {"x": 7000, "y": 7000},
                "shutdownBounty": 300,
            },
            # Teammate kill without assist, but I died 10s later nearby.
            {
                "type": "CHAMPION_KILL",
                "timestamp": 700000,
                "killerId": 3,
                "victimId": 8,
                "assistingParticipantIds": [],
                "position": {"x": 1000, "y": 1000},
                "shutdownBounty": 400,
            },
            {
                "type": "CHAMPION_KILL",
                "timestamp": 710000,
                "killerId": 5,
                "victimId": 1,
                "assistingParticipantIds": [],
                "position": {"x": 1500, "y": 1000},
                "shutdownBounty": 0,
            },
            # Teammate kill on the other side of the map, I was far away.
            {
                "type": "CHAMPION_KILL",
                "timestamp": 900000,
                "killerId": 4,
                "victimId": 9,
                "assistingParticipantIds": [],
                "position": {"x": 14000, "y": 14000},
                "shutdownBounty": 250,
            },
            {
                "type": "CHAMPION_KILL",
                "timestamp": 905000,
                "killerId": 1,
                "victimId": 10,
                "assistingParticipantIds": [],
                "position": {"x": 1000, "y": 1000},
                "shutdownBounty": 0,
            },
            # Same position but outside the +/-15s window.
            {
                "type": "CHAMPION_KILL",
                "timestamp": 1200000,
                "killerId": 2,
                "victimId": 10,
                "assistingParticipantIds": [],
                "position": {"x": 1000, "y": 1000},
                "shutdownBounty": 150,
            },
            {
                "type": "CHAMPION_KILL",
                "timestamp": 1230000,
                "killerId": 1,
                "victimId": 9,
                "assistingParticipantIds": [],
                "position": {"x": 1000, "y": 1000},
                "shutdownBounty": 0,
            },
            # Teammate kill within the window; my assist event has no position.
            {
                "type": "CHAMPION_KILL",
                "timestamp": 1500000,
                "killerId": 3,
                "victimId": 10,
                "assistingParticipantIds": [],
                "position": {"x": 5000, "y": 5000},
                "shutdownBounty": 200,
            },
            {
                "type": "CHAMPION_KILL",
                "timestamp": 1505000,
                "killerId": 4,
                "victimId": 9,
                "assistingParticipantIds": [1],
                "shutdownBounty": 0,
            },
            # Objective rewards: only enemy-owned buildings / our monsters count.
            {
                "type": "BUILDING_KILL",
                "timestamp": 1600000,
                "buildingType": "TOWER_BUILDING",
                "teamId": 200,
                "bounty": 250,
            },
            {
                "type": "BUILDING_KILL",
                "timestamp": 1605000,
                "buildingType": "TOWER_BUILDING",
                "teamId": 100,
                "bounty": 300,
            },
            {
                "type": "ELITE_MONSTER_KILL",
                "timestamp": 1610000,
                "monsterType": "DRAGON",
                "killerTeamId": 100,
                "bounty": 500,
            },
            {
                "type": "ELITE_MONSTER_KILL",
                "timestamp": 1615000,
                "monsterType": "DRAGON",
                "killerTeamId": 200,
                "bounty": 500,
            },
            {
                "type": "ELITE_MONSTER_KILL",
                "timestamp": 1620000,
                "monsterType": "HORDE",
                "killerId": 2,
                "bounty": 125,
            },
            {
                "type": "ELITE_MONSTER_KILL",
                "timestamp": 1625000,
                "monsterType": "BARON_NASHOR",
                "killerId": 7,
                "bounty": 500,
            },
        ]

        stats = run_parser(events, my_pid=1, my_team_id=100, opp_pid=6)

        # Kill bounties.
        self.assertEqual(stats["bounties_collected"], 500)
        self.assertEqual(stats["team_kill_bounties_total"], 1800)
        self.assertEqual(stats["teammates_bounties_total"], 1300)
        self.assertEqual(stats["teammates_bounties_with_me"], 900)
        self.assertEqual(stats["teammates_bounties_without_me"], 400)
        self.assertEqual(stats["team_bounties_with_me"], 1400)
        self.assertEqual(stats["team_bounties_without_me"], 400)
        self.assertEqual(stats["team_bounties_presence_pct"], 77.78)
        self.assertEqual(stats["team_kill_bounties_count"], 6)
        self.assertEqual(stats["teammates_bounties_with_me_count"], 3)
        self.assertEqual(stats["teammates_bounties_without_me_count"], 2)

        # Objective bounties are separate from kill metrics.
        self.assertEqual(stats["team_objective_bounties_total"], 875)
        self.assertEqual(stats["team_bounties_total"], 2675)
        self.assertEqual(stats["team_kill_bounties_total"], 1800)
        self.assertEqual(stats["team_bounties_with_me"], 1400)
        self.assertEqual(stats["team_bounties_presence_pct"], 77.78)

    def test_presence_pct_is_none_without_team_kill_bounties(self):
        stats = run_parser([])
        self.assertEqual(stats["team_kill_bounties_total"], 0)
        self.assertIsNone(stats["team_bounties_presence_pct"])
        self.assertEqual(stats["team_objective_bounties_total"], 0)
        self.assertEqual(stats["team_bounties_total"], 0)

    def test_red_side_objective_bounties_use_enemy_owner(self):
        events = [
            {
                "type": "BUILDING_KILL",
                "timestamp": 900000,
                "buildingType": "TOWER_BUILDING",
                "teamId": 100,
                "bounty": 200,
            },
            {
                "type": "BUILDING_KILL",
                "timestamp": 910000,
                "buildingType": "TOWER_BUILDING",
                "teamId": 200,
                "bounty": 300,
            },
            {
                "type": "ELITE_MONSTER_KILL",
                "timestamp": 920000,
                "monsterType": "BARON_NASHOR",
                "killerTeamId": 200,
                "bounty": 400,
            },
        ]
        stats = run_parser(events, my_pid=6, my_team_id=200, opp_pid=1)
        self.assertEqual(stats["team_objective_bounties_total"], 600)
        self.assertEqual(stats["team_kill_bounties_total"], 0)
        self.assertEqual(stats["team_bounties_total"], 600)


class DeathTimingTests(unittest.TestCase):
    def test_death_uses_nearest_and_at_or_before_frames(self):
        frames = []
        for minute in range(38):
            frames.append(
                {
                    "timestamp": minute * 60000,
                    "participantFrames": {},
                    "events": [],
                }
            )
        # Death at 1:59 (119s): nearest frame is 2:00, last frame <= death is 1:00.
        frames[1]["participantFrames"] = {
            "1": {"currentGold": 400},
            "2": {"position": {"x": 1000, "y": 1000}},
        }
        frames[2]["participantFrames"] = {
            "1": {"currentGold": 999},
            "2": {"position": {"x": 10500, "y": 10000}},
        }
        death = {
            "type": "CHAMPION_KILL",
            "timestamp": 119000,
            "killerId": 6,
            "victimId": 1,
            "assistingParticipantIds": [],
            "position": {"x": 10000, "y": 10000},
            "shutdownBounty": 0,
        }
        frames[1]["events"].append(death)

        stats = parse_timeline_extended(
            build_timeline_from_frames(frames),
            1,
            6,
            None,
            {1, 2, 3, 4, 5},
            {6, 7, 8, 9, 10},
            {},
            2100,
            ITEM_PRICES,
            my_team_id=100,
        )

        # Nearest frame (2:00) has a teammate within 2500 units.
        self.assertEqual(stats["isolated_deaths"], 0)
        # Gold is taken from the 1:00 frame, not the future 2:00 frame.
        self.assertEqual(stats["gold_unspent_at_death_avg"], 400)

    def test_horde_and_atakhan_count_for_deaths_before_objective(self):
        events = [
            {
                "type": "CHAMPION_KILL",
                "timestamp": 400000,
                "killerId": 6,
                "victimId": 1,
                "assistingParticipantIds": [],
            },
            {
                "type": "ELITE_MONSTER_KILL",
                "timestamp": 430000,
                "monsterType": "HORDE",
                "killerTeamId": 200,
            },
            {
                "type": "CHAMPION_KILL",
                "timestamp": 700000,
                "killerId": 6,
                "victimId": 1,
                "assistingParticipantIds": [],
            },
            {
                "type": "ELITE_MONSTER_KILL",
                "timestamp": 730000,
                "monsterType": "ATAKHAN",
                "killerTeamId": 200,
            },
        ]
        stats = run_parser(events, my_pid=1, my_team_id=100, opp_pid=6)
        self.assertEqual(stats["deaths_before_objective_60s"], 2)


class FakeClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, url):
        self.calls.append(url)
        if not self.responses:
            return None
        return self.responses.pop(0)


class FallbackAndCacheTests(unittest.TestCase):
    def test_unfiltered_fallback_is_opt_in(self):
        client = FakeClient([[], ["EUW1_1"]])
        result = list(
            iter_match_ids_with_fallback(
                client,
                "europe",
                "puuid",
                "&type=ranked",
                "&startTime=1&endTime=2",
            )
        )
        self.assertEqual(result, [])
        self.assertEqual(len(client.calls), 1)

        client = FakeClient([[], ["EUW1_1"]])
        result = list(
            iter_match_ids_with_fallback(
                client,
                "europe",
                "puuid",
                "&type=ranked",
                "&startTime=1&endTime=2",
                allow_unfiltered_fallback=True,
            )
        )
        self.assertEqual(result, ["EUW1_1"])
        self.assertEqual(len(client.calls), 2)

    def test_account_cache_is_reused_and_refreshed_after_ttl(self):
        with tempfile.TemporaryDirectory() as tmp:
            cache_path = Path(tmp) / "accounts.json"
            now = datetime.now(timezone.utc)
            cache_path.write_text(
                json.dumps(
                    {
                        "name#tag": {
                            "puuid": "PUUID1",
                            "region": "europe",
                            "updated_at": now.isoformat(),
                        }
                    }
                ),
                encoding="utf-8",
            )

            client = FakeClient([])
            puuid, region = resolve_account_identity(
                "Name", "TAG", client, cache_path=cache_path
            )
            self.assertEqual((puuid, region), ("PUUID1", "europe"))
            self.assertEqual(client.calls, [])

            expired = (now - timedelta(hours=25)).isoformat()
            cache_path.write_text(
                json.dumps(
                    {
                        "name#tag": {
                            "puuid": "OLD",
                            "region": "europe",
                            "updated_at": expired,
                        }
                    }
                ),
                encoding="utf-8",
            )
            client = FakeClient([{"puuid": "PUUID2"}])
            puuid, region = resolve_account_identity(
                "Name",
                "TAG",
                client,
                region_override="europe",
                cache_path=cache_path,
            )
            self.assertEqual((puuid, region), ("PUUID2", "europe"))
            self.assertEqual(len(client.calls), 1)
            saved = json.loads(cache_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["name#tag"]["puuid"], "PUUID2")


if __name__ == "__main__":
    unittest.main()
