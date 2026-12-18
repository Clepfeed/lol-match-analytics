"""Unit tests for the timeline parser (no network / Riot API needed)."""

from main import parse_timeline_extended

ITEM_PRICES = {
    3031: {"name": "Infinity Edge", "gold": 3400, "is_completed": True},
    6672: {"name": "Kraken Slayer", "gold": 3100, "is_completed": True},
    1001: {"name": "Boots", "gold": 300, "is_completed": False},
}


def build_timeline(events, duration_sec=2100):
    """Build a minimal Timeline-v5 payload with one frame per minute."""
    frames = [
        {"timestamp": minute * 60000, "participantFrames": {}, "events": []}
        for minute in range(duration_sec // 60 + 2)
    ]
    for event in events:
        idx = min(
            len(frames) - 1,
            max(0, int(event.get("timestamp", 0) // 60000)),
        )
        frames[idx]["events"].append(event)
    return {"info": {"frameInterval": 60000, "frames": frames}}


def run_parser(events, *, my_pid, my_team_id, opp_pid, item_prices=None):
    if my_team_id == 100:
        my_team_pids = {1, 2, 3, 4, 5}
        enemy_team_pids = {6, 7, 8, 9, 10}
    else:
        my_team_pids = {6, 7, 8, 9, 10}
        enemy_team_pids = {1, 2, 3, 4, 5}

    return parse_timeline_extended(
        build_timeline(events),
        my_pid,
        opp_pid,
        None,
        my_team_pids,
        enemy_team_pids,
        {},
        2100,
        item_prices or ITEM_PRICES,
        my_team_id=my_team_id,
    )


def test_blue_side_buildings_shutdowns_and_item_undo():
    events = [
        {
            "type": "CHAMPION_KILL",
            "timestamp": 300000,
            "killerId": 1,
            "victimId": 10,
            "assistingParticipantIds": [],
            "bounty": 300,
            "shutdownBounty": 500,
        },
        {
            "type": "CHAMPION_KILL",
            "timestamp": 310000,
            "killerId": 6,
            "victimId": 1,
            "assistingParticipantIds": [7],
            "bounty": 300,
            "shutdownBounty": 250,
        },
        # Completed item bought, an extra one bought, then refunded.
        {
            "type": "ITEM_PURCHASED",
            "timestamp": 600000,
            "participantId": 1,
            "itemId": 3031,
        },
        {
            "type": "ITEM_PURCHASED",
            "timestamp": 900000,
            "participantId": 1,
            "itemId": 3031,
        },
        {
            "type": "ITEM_UNDO",
            "timestamp": 950000,
            "participantId": 1,
            "beforeId": 3031,
            "afterId": 0,
        },
        # Refunding a non-completed item must not remove a spike.
        {
            "type": "ITEM_PURCHASED",
            "timestamp": 1000000,
            "participantId": 1,
            "itemId": 1001,
        },
        {
            "type": "ITEM_UNDO",
            "timestamp": 1001000,
            "participantId": 1,
            "beforeId": 1001,
            "afterId": 0,
        },
        # teamId is the owner of the destroyed building.
        {
            "type": "BUILDING_KILL",
            "timestamp": 1100000,
            "buildingType": "TOWER_BUILDING",
            "teamId": 200,
        },
        {
            "type": "BUILDING_KILL",
            "timestamp": 1110000,
            "buildingType": "TOWER_BUILDING",
            "teamId": 100,
        },
        {
            "type": "BUILDING_KILL",
            "timestamp": 1120000,
            "buildingType": "INHIBITOR_BUILDING",
            "teamId": 200,
        },
        {
            "type": "BUILDING_KILL",
            "timestamp": 1130000,
            "buildingType": "INHIBITOR_BUILDING",
            "teamId": 100,
        },
        {
            "type": "ELITE_MONSTER_KILL",
            "timestamp": 1200000,
            "monsterType": "DRAGON",
            "killerTeamId": 100,
        },
        {
            "type": "ELITE_MONSTER_KILL",
            "timestamp": 1210000,
            "monsterType": "DRAGON",
            "killerTeamId": 200,
        },
        {
            "type": "ELITE_MONSTER_KILL",
            "timestamp": 1220000,
            "monsterType": "BARON_NASHOR",
            "killerTeamId": 100,
        },
    ]

    stats = run_parser(events, my_pid=1, my_team_id=100, opp_pid=6)

    # Blue side: enemy-owned buildings destroyed by us are "team" towers.
    assert stats["towers_team_at_31"] == 1
    assert stats["towers_enemy_at_31"] == 1
    assert stats["inhibs_team_at_31"] == 1
    assert stats["inhibs_enemy_at_31"] == 1
    assert stats["dragons_team_at_31"] == 1
    assert stats["dragons_enemy_at_31"] == 1
    assert stats["barons_team_at_31"] == 1
    assert stats["barons_enemy_at_31"] == 0

    # Only shutdownBounty counts, not the base kill bounty.
    assert stats["bounties_collected"] == 500
    assert stats["bounties_given"] == 250

    # The refunded second IE must not count as a completed-item spike.
    assert stats["item_1_completed_timestamp"] == "10:00"
    assert stats["item_2_completed_timestamp"] is None


def test_red_side_buildings_and_monsters_are_not_inverted():
    events = [
        {"type": "CHAMPION_KILL", "timestamp": 200000, "killerId": 6,
         "victimId": 1, "assistingParticipantIds": [], "shutdownBounty": 300},
        {
            "type": "BUILDING_KILL",
            "timestamp": 1000000,
            "buildingType": "TOWER_BUILDING",
            "teamId": 100,
        },
        {
            "type": "BUILDING_KILL",
            "timestamp": 1010000,
            "buildingType": "TOWER_BUILDING",
            "teamId": 200,
        },
        {
            "type": "BUILDING_KILL",
            "timestamp": 1020000,
            "buildingType": "INHIBITOR_BUILDING",
            "teamId": 100,
        },
        {
            "type": "ELITE_MONSTER_KILL",
            "timestamp": 1100000,
            "monsterType": "DRAGON",
            "killerTeamId": 200,
        },
        {
            "type": "ELITE_MONSTER_KILL",
            "timestamp": 1110000,
            "monsterType": "DRAGON",
            "killerTeamId": 100,
        },
        {
            "type": "ELITE_MONSTER_KILL",
            "timestamp": 1120000,
            "monsterType": "RIFT_HERALD",
            "killerTeamId": 200,
        },
    ]

    stats = run_parser(events, my_pid=6, my_team_id=200, opp_pid=1)

    # Red side (team 200) must still see its own towers as "team".
    assert stats["towers_team_at_31"] == 1
    assert stats["towers_enemy_at_31"] == 1
    assert stats["inhibs_team_at_31"] == 1
    assert stats["inhibs_enemy_at_31"] == 0
    assert stats["dragons_team_at_31"] == 1
    assert stats["dragons_enemy_at_31"] == 1
    assert stats["heralds_team_at_31"] == 1
    assert stats["heralds_enemy_at_31"] == 0
    assert stats["bounties_collected"] == 300


def test_deaths_before_objective_only_count_enemy_takeovers():
    events = [
        # Death, then the enemy takes Dragon 30s later -> counts.
        {"type": "CHAMPION_KILL", "timestamp": 400000, "killerId": 6,
         "victimId": 1, "assistingParticipantIds": [7]},
        {"type": "ELITE_MONSTER_KILL", "timestamp": 430000,
         "monsterType": "DRAGON", "killerTeamId": 200},
        # Death, then our team wins the fight and takes Dragon -> does not count.
        {"type": "CHAMPION_KILL", "timestamp": 700000, "killerId": 6,
         "victimId": 1, "assistingParticipantIds": [7]},
        {"type": "ELITE_MONSTER_KILL", "timestamp": 720000,
         "monsterType": "DRAGON", "killerTeamId": 100},
        # Death, then the enemy takes Baron 50s later -> counts.
        {"type": "CHAMPION_KILL", "timestamp": 900000, "killerId": 6,
         "victimId": 1, "assistingParticipantIds": []},
        {"type": "ELITE_MONSTER_KILL", "timestamp": 950000,
         "monsterType": "BARON_NASHOR", "killerTeamId": 200},
        # Objective 70s after the death is outside the 60s window.
        {"type": "CHAMPION_KILL", "timestamp": 1000000, "killerId": 6,
         "victimId": 1, "assistingParticipantIds": []},
        {"type": "ELITE_MONSTER_KILL", "timestamp": 1070000,
         "monsterType": "DRAGON", "killerTeamId": 200},
        # An objective killed before the death is not "after" it.
        {"type": "ELITE_MONSTER_KILL", "timestamp": 1180000,
         "monsterType": "RIFT_HERALD", "killerTeamId": 200},
        {"type": "CHAMPION_KILL", "timestamp": 1200000, "killerId": 6,
         "victimId": 1, "assistingParticipantIds": []},
    ]

    stats = run_parser(events, my_pid=1, my_team_id=100, opp_pid=6)

    assert stats["deaths_before_objective_60s"] == 2
