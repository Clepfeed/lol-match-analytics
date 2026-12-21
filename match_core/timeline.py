"""Timeline parsing, shared game constants and timeline-derived metrics."""

from __future__ import annotations

import bisect
import math

FRAME_MATCH_TOLERANCE_MS = 30_000

ROLE_MAP = {
    "TOP": "TOP",
    "JUNGLE": "JUNGLE",
    "MIDDLE": "MID",
    "BOTTOM": "BOTTOM",
    "UTILITY": "SUPPORT",
    "": "UNKNOWN",
}

QUEUE_NAMES = {
    420: "Ranked Solo/Duo",
    440: "Ranked Flex",
    400: "Normal Draft",
    430: "Normal Blind",
    490: "Normal Quickplay",
    450: "ARAM",
    1700: "Arena",
}

SPELL_MAP = {
    1: "Cleanse",
    3: "Exhaust",
    4: "Flash",
    6: "Ghost",
    7: "Heal",
    11: "Smite",
    12: "Teleport",
    13: "Clarity",
    14: "Ignite",
    21: "Barrier",
    32: "Snowball",
}

SR_RANKED_QUEUES = {420, 440}
SR_NORMAL_QUEUES = {400, 430, 490}
SR_ALL_QUEUES = SR_RANKED_QUEUES | SR_NORMAL_QUEUES

QUEUE_MODE_IDS = {
    "solo": {420},
    "ranked": SR_RANKED_QUEUES,
    "normal": SR_NORMAL_QUEUES,
    "both": SR_ALL_QUEUES,
}
QUEUE_CHOICES = ["solo", "ranked", "normal", "both", "all"]


def format_duration(seconds: int | float | None) -> str | None:
    if seconds is None:
        return None
    s = int(seconds)
    return f"{s // 60:02d}:{s % 60:02d}"


def _default_timeline_stats(game_duration_sec: int) -> dict:
    return {
        # Срезы 15m
        "kills_at_15": 0,
        "deaths_at_15": 0,
        "assists_at_15": 0,
        "opp_kills_at_15": None,
        "opp_deaths_at_15": None,
        "opp_assists_at_15": None,
        "opp_kills_on_me_at_15": None,
        "opp_kills_on_teammates_at_15": None,
        "gold_diff_at_15": None,
        "cs_diff_at_15": None,
        "level_diff_at_15": None,
        "team_kills_at_15": 0,
        "team_deaths_at_15": 0,
        "team_gold_diff_at_15": None,
        "top_gold_diff_at_15": None,
        "jungle_gold_diff_at_15": None,
        "mid_gold_diff_at_15": None,
        "bottom_gold_diff_at_15": None,
        "support_gold_diff_at_15": None,
        # Срезы 31m
        "reached_31m": game_duration_sec >= 1860,
        "kills_at_31": None,
        "deaths_at_31": None,
        "assists_at_31": None,
        "cs_at_31": None,
        "gold_at_31": None,
        "level_at_31": None,
        "opp_kills_at_31": None,
        "opp_deaths_at_31": None,
        "opp_assists_at_31": None,
        "opp_kills_on_me_at_31": None,
        "opp_kills_on_teammates_at_31": None,
        "gold_diff_at_31": None,
        "cs_diff_at_31": None,
        "level_diff_at_31": None,
        "team_kills_at_31": None,
        "team_deaths_at_31": None,
        "team_gold_diff_at_31": None,
        "top_gold_diff_at_31": None,
        "jungle_gold_diff_at_31": None,
        "mid_gold_diff_at_31": None,
        "bottom_gold_diff_at_31": None,
        "support_gold_diff_at_31": None,
        "dragons_team_at_31": None,
        "dragons_enemy_at_31": None,
        "barons_team_at_31": None,
        "barons_enemy_at_31": None,
        "heralds_team_at_31": None,
        "heralds_enemy_at_31": None,
        "voidgrubs_team_at_31": None,
        "voidgrubs_enemy_at_31": None,
        "towers_team_at_31": None,
        "towers_enemy_at_31": None,
        "inhibs_team_at_31": None,
        "inhibs_enemy_at_31": None,
        # Метрики смертей и ошибок
        "solo_deaths": 0,
        "isolated_deaths": 0,
        "first_death_timestamp": None,
        "first_death_seconds": None,
        "deaths_before_objective_60s": 0,
        "deaths_by_enemy_jungler_at_15": 0,
        "first_blood_victim": False,
        "bounties_collected": 0,
        "bounties_given": 0,
        "gold_unspent_at_death_avg": 0,
        # Командные баунти (киллы)
        "team_kill_bounties_total": 0,
        "teammates_bounties_total": 0,
        "teammates_bounties_with_me": 0,
        "teammates_bounties_without_me": 0,
        "team_bounties_with_me": 0,
        "team_bounties_without_me": 0,
        "team_bounties_presence_pct": None,
        "team_kill_bounties_count": 0,
        "teammates_bounties_with_me_count": 0,
        "teammates_bounties_without_me_count": 0,
        # Командные баунти (объекты)
        "team_objective_bounties_total": 0,
        "team_bounties_total": 0,
        # Темп и спайки
        "level_6_timestamp": None,
        "level_6_seconds": None,
        "item_1_completed_timestamp": None,
        "item_2_completed_timestamp": None,
        "item_1_time_diff_vs_opp": None,
        "item_1_time_diff_vs_opp_sec": None,
    }


class FrameLookup:
    """Fast timestamp-based lookup over timeline frames."""

    def __init__(self, frames: list[dict]):
        indexed = sorted(
            enumerate(frames),
            key=lambda pair: (pair[1].get("timestamp", 0) or 0, pair[0]),
        )
        self.frames = [frame for _, frame in indexed]
        self.timestamps = [
            int(frame.get("timestamp", 0) or 0) for frame in self.frames
        ]

    def nearest(
        self,
        target_ts: int,
        tolerance_ms: int | None = FRAME_MATCH_TOLERANCE_MS,
    ) -> dict | None:
        if not self.frames:
            return None
        idx = bisect.bisect_left(self.timestamps, target_ts)
        candidates = []
        if idx < len(self.frames):
            candidates.append(idx)
        if idx > 0:
            candidates.append(idx - 1)
        best = min(
            candidates, key=lambda i: abs(self.timestamps[i] - target_ts)
        )
        if (
            tolerance_ms is not None
            and abs(self.timestamps[best] - target_ts) > tolerance_ms
        ):
            return None
        return self.frames[best]

    def at_or_before(self, target_ts: int) -> dict | None:
        if not self.frames:
            return None
        idx = bisect.bisect_right(self.timestamps, target_ts) - 1
        if idx < 0:
            return None
        return self.frames[idx]


def _resolve_monster_killer_team(
    event: dict,
    my_team_id: int,
    enemy_team_id: int,
    my_team_pids: set[int],
) -> int | None:
    killer_team = event.get("killerTeamId")
    if not killer_team:
        killer_id = event.get("killerId")
        if killer_id:
            killer_team = (
                my_team_id if killer_id in my_team_pids else enemy_team_id
            )
    return killer_team


def extract_champion_kill_records(events: list[dict]) -> list[dict]:
    records = []
    for event in events:
        if event.get("type") != "CHAMPION_KILL":
            continue
        records.append(
            {
                "timestamp": event.get("timestamp", 0) or 0,
                "killerId": event.get("killerId"),
                "victimId": event.get("victimId"),
                "assistingParticipantIds": list(
                    event.get("assistingParticipantIds") or []
                ),
                "position": event.get("position"),
                "shutdownBounty": event.get("shutdownBounty", 0) or 0,
            }
        )
    return records


def _positions_within_range(
    pos_a: dict | None, pos_b: dict | None, max_distance: float = 3000.0
) -> bool:
    if not pos_a or not pos_b:
        return True
    ax, ay = pos_a.get("x"), pos_a.get("y")
    bx, by = pos_b.get("x"), pos_b.get("y")
    if ax is None or ay is None or bx is None or by is None:
        return True
    return math.hypot(ax - bx, ay - by) <= max_distance


def is_player_present_in_fight(
    target_kill: dict,
    all_kills: list[dict],
    my_pid: int,
    time_window_ms: int = 15_000,
    max_distance: float = 3000.0,
) -> bool:
    """Check whether my_pid participated in the fight around a teammate kill."""
    if my_pid in (target_kill.get("assistingParticipantIds") or []):
        return True

    kill_ts = target_kill.get("timestamp", 0) or 0
    kill_pos = target_kill.get("position")
    for candidate in all_kills:
        if candidate is target_kill:
            continue
        candidate_ts = candidate.get("timestamp", 0) or 0
        if abs(candidate_ts - kill_ts) > time_window_ms:
            continue
        involved = (
            candidate.get("killerId") == my_pid
            or my_pid in (candidate.get("assistingParticipantIds") or [])
            or candidate.get("victimId") == my_pid
        )
        if not involved:
            continue
        if not _positions_within_range(
            kill_pos, candidate.get("position"), max_distance
        ):
            continue
        return True
    return False


def compute_kill_bounty_stats(
    kills: list[dict],
    my_pid: int,
    my_team_pids: set[int],
) -> dict:
    stats = {
        "bounties_collected": 0,
        "team_kill_bounties_total": 0,
        "teammates_bounties_total": 0,
        "teammates_bounties_with_me": 0,
        "teammates_bounties_without_me": 0,
        "team_bounties_with_me": 0,
        "team_bounties_without_me": 0,
        "team_bounties_presence_pct": None,
        "team_kill_bounties_count": 0,
        "teammates_bounties_with_me_count": 0,
        "teammates_bounties_without_me_count": 0,
    }

    for kill in kills:
        shutdown = kill.get("shutdownBounty", 0) or 0
        killer = kill.get("killerId")

        if killer == my_pid:
            stats["bounties_collected"] += shutdown

        if killer not in my_team_pids:
            continue

        stats["team_kill_bounties_total"] += shutdown
        if shutdown > 0:
            stats["team_kill_bounties_count"] += 1

        if killer != my_pid and shutdown > 0:
            if is_player_present_in_fight(kill, kills, my_pid):
                stats["teammates_bounties_with_me"] += shutdown
                stats["teammates_bounties_with_me_count"] += 1
            else:
                stats["teammates_bounties_without_me_count"] += 1

    stats["teammates_bounties_total"] = (
        stats["team_kill_bounties_total"] - stats["bounties_collected"]
    )
    stats["teammates_bounties_without_me"] = (
        stats["teammates_bounties_total"]
        - stats["teammates_bounties_with_me"]
    )
    stats["team_bounties_with_me"] = (
        stats["bounties_collected"] + stats["teammates_bounties_with_me"]
    )
    stats["team_bounties_without_me"] = stats["teammates_bounties_without_me"]
    total = stats["team_kill_bounties_total"]
    stats["team_bounties_presence_pct"] = (
        round((stats["team_bounties_with_me"] / total) * 100, 2)
        if total > 0
        else None
    )
    return stats


def compute_objective_bounty_total(
    events: list[dict],
    my_team_id: int,
    my_team_pids: set[int],
) -> int:
    total = 0
    for event in events:
        etype = event.get("type")
        if etype == "BUILDING_KILL":
            # teamId is the owner of the destroyed building.
            owner_team = event.get("teamId")
            if owner_team in (100, 200) and owner_team != my_team_id:
                total += event.get("bounty", 0) or 0
        elif etype == "ELITE_MONSTER_KILL":
            killer_team = event.get("killerTeamId")
            if not killer_team:
                killer_id = event.get("killerId")
                killer_team = (
                    my_team_id if killer_id in my_team_pids else None
                )
            if killer_team == my_team_id:
                total += event.get("bounty", 0) or 0
    return total


def apply_frame_snapshot(
    data: dict,
    suffix: str,
    frame: dict,
    my_pid: int,
    opp_pid: int | None,
    my_team_pids: set[int],
    enemy_team_pids: set[int],
    role_to_pids: dict,
) -> None:
    pf = frame.get("participantFrames", {}) if frame else {}
    if not pf:
        return

    my_team_gold = sum(
        pf.get(str(pid), {}).get("totalGold", 0) for pid in my_team_pids
    )
    opp_team_gold = sum(
        pf.get(str(pid), {}).get("totalGold", 0) for pid in enemy_team_pids
    )
    data[f"team_gold_diff_at_{suffix}"] = my_team_gold - opp_team_gold

    for role_key in ["TOP", "JUNGLE", "MID", "BOTTOM", "SUPPORT"]:
        pair = role_to_pids.get(role_key)
        if pair and pair.get("my") and pair.get("opp"):
            g_my = pf.get(str(pair["my"]), {}).get("totalGold", 0)
            g_opp = pf.get(str(pair["opp"]), {}).get("totalGold", 0)
            data[f"{role_key.lower()}_gold_diff_at_{suffix}"] = g_my - g_opp

    my_pf = pf.get(str(my_pid), {})
    if suffix == "31":
        data["gold_at_31"] = my_pf.get("totalGold", 0)
        data["cs_at_31"] = my_pf.get("minionsKilled", 0) + my_pf.get(
            "jungleMinionsKilled", 0
        )
        data["level_at_31"] = my_pf.get("level", 1)

    if opp_pid:
        opp_pf = pf.get(str(opp_pid), {})
        my_gold = my_pf.get("totalGold", 0)
        opp_gold = opp_pf.get("totalGold", 0)
        data[f"gold_diff_at_{suffix}"] = my_gold - opp_gold

        cs_my = my_pf.get("minionsKilled", 0) + my_pf.get(
            "jungleMinionsKilled", 0
        )
        cs_opp = opp_pf.get("minionsKilled", 0) + opp_pf.get(
            "jungleMinionsKilled", 0
        )
        data[f"cs_diff_at_{suffix}"] = cs_my - cs_opp
        data[f"level_diff_at_{suffix}"] = my_pf.get(
            "level", 1
        ) - opp_pf.get("level", 1)


def parse_timeline_extended(
    timeline_data: dict,
    my_pid: int,
    opp_pid: int | None,
    enemy_jg_pid: int | None,
    my_team_pids: set[int],
    enemy_team_pids: set[int],
    role_to_pids: dict,
    game_duration_sec: int,
    item_prices: dict,
    my_team_id: int = 100,
) -> dict:
    data = _default_timeline_stats(game_duration_sec)
    if not timeline_data or "info" not in timeline_data:
        return data

    frames = timeline_data["info"].get("frames", [])
    if not frames:
        data["reached_31m"] = False
        return data

    ts_15 = 15 * 60 * 1000
    ts_31 = 31 * 60 * 1000

    lookup = FrameLookup(frames)
    frame_15 = lookup.nearest(ts_15)
    if frame_15 is None:
        frame_15 = lookup.at_or_before(ts_15) or frames[0]
    frame_31 = lookup.nearest(ts_31)
    data["reached_31m"] = bool(game_duration_sec >= 1860 and frame_31 is not None)

    events = [
        event
        for frame in frames
        for event in (frame.get("events") or [])
    ]

    kill_records = extract_champion_kill_records(events)
    data.update(compute_kill_bounty_stats(kill_records, my_pid, my_team_pids))
    data["team_objective_bounties_total"] = compute_objective_bounty_total(
        events, my_team_id, my_team_pids
    )
    data["team_bounties_total"] = (
        data["team_kill_bounties_total"]
        + data["team_objective_bounties_total"]
    )

    enemy_team_id = 200 if my_team_id == 100 else 100

    my_k15 = my_d15 = my_a15 = 0
    opp_k15 = opp_d15 = opp_a15 = 0
    opp_on_me15 = opp_on_team15 = 0
    team_k15 = team_d15 = 0

    my_k31 = my_d31 = my_a31 = 0
    opp_k31 = opp_d31 = opp_a31 = 0
    opp_on_me31 = opp_on_team31 = 0
    team_k31 = team_d31 = 0

    dragons_my31 = dragons_opp31 = 0
    barons_my31 = barons_opp31 = 0
    heralds_my31 = heralds_opp31 = 0
    grubs_my31 = grubs_opp31 = 0
    towers_my31 = towers_opp31 = 0
    inhibs_my31 = inhibs_opp31 = 0

    first_blood_seen = False
    my_unspent_golds = []

    # (timestamp, killer_team_id) for deaths_before_objective_60s
    epic_monster_events = []
    epic_monster_types = {
        "DRAGON",
        "BARON_NASHOR",
        "RIFT_HERALD",
        "HORDE",
        "ATAKHAN",
    }
    for event in events:
        if (
            event.get("type") == "ELITE_MONSTER_KILL"
            and event.get("monsterType") in epic_monster_types
        ):
            epic_monster_events.append(
                (
                    event.get("timestamp", 0) or 0,
                    _resolve_monster_killer_team(
                        event, my_team_id, enemy_team_id, my_team_pids
                    ),
                )
            )

    # (timestamp, item_id) for completed items
    my_completed_items = []
    opp_completed_items = []

    def remove_completed_item(items: list, item_id: int):
        """ITEM_UNDO: drop the latest purchase of this item, if tracked."""
        for idx in range(len(items) - 1, -1, -1):
            if items[idx][1] == item_id:
                del items[idx]
                return
        if items:
            items.pop()

    for event in events:
        ets = event.get("timestamp", 0) or 0
        etype = event.get("type")

        # Взятие 6-го уровня
        if (
            etype == "LEVEL_UP"
            and event.get("participantId") == my_pid
            and event.get("level") == 6
        ):
            if data["level_6_seconds"] is None:
                data["level_6_seconds"] = int(ets / 1000)
                data["level_6_timestamp"] = format_duration(
                    data["level_6_seconds"]
                )

        # Спайки предметов игрока и оппонента
        if etype == "ITEM_PURCHASED":
            pid = event.get("participantId")
            item_id = event.get("itemId", 0)
            if item_prices.get(item_id, {}).get("is_completed", False):
                if pid == my_pid:
                    my_completed_items.append((ets, item_id))
                elif opp_pid and pid == opp_pid:
                    opp_completed_items.append((ets, item_id))

        # Отмена покупки (Riot refund): убираем ошибочный спайк
        if etype == "ITEM_UNDO":
            pid = event.get("participantId")
            before_id = event.get("beforeId", 0)
            if item_prices.get(before_id, {}).get("is_completed", False):
                if pid == my_pid:
                    remove_completed_item(my_completed_items, before_id)
                elif opp_pid and pid == opp_pid:
                    remove_completed_item(opp_completed_items, before_id)

        # Убийства и смерти
        if etype == "CHAMPION_KILL":
            killer = event.get("killerId")
            victim = event.get("victimId")
            assists = event.get("assistingParticipantIds", []) or []
            # 'bounty' is base kill gold; real streak shutdowns are here.
            shutdown_bounty = event.get("shutdownBounty", 0) or 0

            # Первая кровь на карте
            if not first_blood_seen:
                first_blood_seen = True
                if victim == my_pid:
                    data["first_blood_victim"] = True

            # Анализ смертей игрока
            if victim == my_pid:
                if data["first_death_seconds"] is None:
                    data["first_death_seconds"] = int(ets / 1000)
                    data["first_death_timestamp"] = format_duration(
                        data["first_death_seconds"]
                    )

                if len(assists) == 0:
                    data["solo_deaths"] += 1

                data["bounties_given"] += shutdown_bounty

                # Неизрасходованное золото при смерти: последний фрейм
                # строго до или в момент смерти (по реальному timestamp).
                death_frame = lookup.at_or_before(ets)
                if death_frame is not None:
                    gold_at_f = (
                        death_frame.get("participantFrames", {})
                        .get(str(my_pid), {})
                        .get("currentGold", 0)
                    )
                    my_unspent_golds.append(gold_at_f)

                # Смерть перед объектом за 60 секунд: объект должна
                # забрать именно вражеская команда.
                if any(
                    0 < (obj_t - ets) <= 60000
                    and obj_team is not None
                    and obj_team != my_team_id
                    for obj_t, obj_team in epic_monster_events
                ):
                    data["deaths_before_objective_60s"] += 1

                # Изолированная смерть (нет союзников ближе 2500 единиц)
                kill_pos = event.get("position")
                if kill_pos:
                    pos_frame = lookup.nearest(ets, tolerance_ms=None)
                    if pos_frame is not None:
                        f_curr = pos_frame.get("participantFrames", {})
                        teammate_dists = []
                        for t_pid in my_team_pids:
                            if t_pid != my_pid and str(t_pid) in f_curr:
                                t_pos = f_curr[str(t_pid)].get("position")
                                if t_pos:
                                    dist = (
                                        (
                                            kill_pos.get("x", 0)
                                            - t_pos.get("x", 0)
                                        )
                                        ** 2
                                        + (
                                            kill_pos.get("y", 0)
                                            - t_pos.get("y", 0)
                                        )
                                        ** 2
                                    ) ** 0.5
                                    teammate_dists.append(dist)
                        if teammate_dists and min(teammate_dists) > 2500:
                            data["isolated_deaths"] += 1

            # Ганк вражеского лесника до 15:00
            if ets <= ts_15 and victim == my_pid and enemy_jg_pid:
                if killer == enemy_jg_pid or enemy_jg_pid in assists:
                    data["deaths_by_enemy_jungler_at_15"] += 1

            # Срез 15м
            if ets <= ts_15:
                if killer == my_pid:
                    my_k15 += 1
                if victim == my_pid:
                    my_d15 += 1
                if my_pid in assists:
                    my_a15 += 1

                if killer in my_team_pids:
                    team_k15 += 1
                if victim in my_team_pids:
                    team_d15 += 1

                if opp_pid:
                    if killer == opp_pid:
                        opp_k15 += 1
                        if victim == my_pid:
                            opp_on_me15 += 1
                        elif victim in my_team_pids:
                            opp_on_team15 += 1
                    if victim == opp_pid:
                        opp_d15 += 1
                    if opp_pid in assists:
                        opp_a15 += 1

            # Срез 31м
            if ets <= ts_31:
                if killer == my_pid:
                    my_k31 += 1
                if victim == my_pid:
                    my_d31 += 1
                if my_pid in assists:
                    my_a31 += 1

                if killer in my_team_pids:
                    team_k31 += 1
                if victim in my_team_pids:
                    team_d31 += 1

                if opp_pid:
                    if killer == opp_pid:
                        opp_k31 += 1
                        if victim == my_pid:
                            opp_on_me31 += 1
                        elif victim in my_team_pids:
                            opp_on_team31 += 1
                    if victim == opp_pid:
                        opp_d31 += 1
                    if opp_pid in assists:
                        opp_a31 += 1

        elif ets <= ts_31 and etype == "ELITE_MONSTER_KILL":
            mtype = event.get("monsterType")
            msubtype = event.get("monsterSubType", "")
            killer_team = _resolve_monster_killer_team(
                event, my_team_id, enemy_team_id, my_team_pids
            )

            is_my = killer_team == my_team_id
            if mtype == "DRAGON":
                dragons_my31 += 1 if is_my else 0
                dragons_opp31 += 0 if is_my else 1
            elif mtype == "BARON_NASHOR":
                barons_my31 += 1 if is_my else 0
                barons_opp31 += 0 if is_my else 1
            elif mtype == "RIFT_HERALD":
                heralds_my31 += 1 if is_my else 0
                heralds_opp31 += 0 if is_my else 1
            elif mtype == "HORDE" or "HORDE" in msubtype:
                grubs_my31 += 1 if is_my else 0
                grubs_opp31 += 0 if is_my else 1

        elif ets <= ts_31 and etype == "BUILDING_KILL":
            btype = event.get("buildingType")
            bteam = event.get("teamId")
            # teamId is the owner of the destroyed building.
            is_my = bteam == my_team_id
            if btype == "TOWER_BUILDING":
                towers_opp31 += 1 if is_my else 0
                towers_my31 += 0 if is_my else 1
            elif btype == "INHIBITOR_BUILDING":
                inhibs_opp31 += 1 if is_my else 0
                inhibs_my31 += 0 if is_my else 1

    # Запись спайков и сравнение с оппонентом
    if len(my_completed_items) > 0:
        data["item_1_completed_timestamp"] = format_duration(
            my_completed_items[0][0] // 1000
        )
    if len(my_completed_items) > 1:
        data["item_2_completed_timestamp"] = format_duration(
            my_completed_items[1][0] // 1000
        )

    if len(my_completed_items) > 0 and len(opp_completed_items) > 0:
        diff_sec = int(
            (my_completed_items[0][0] - opp_completed_items[0][0]) / 1000
        )
        data["item_1_time_diff_vs_opp_sec"] = diff_sec
        data["item_1_time_diff_vs_opp"] = f"{diff_sec:+d}s"

    if my_unspent_golds:
        data["gold_unspent_at_death_avg"] = int(
            sum(my_unspent_golds) / len(my_unspent_golds)
        )

    data["kills_at_15"] = my_k15
    data["deaths_at_15"] = my_d15
    data["assists_at_15"] = my_a15
    data["team_kills_at_15"] = team_k15
    data["team_deaths_at_15"] = team_d15

    pf15 = frame_15.get("participantFrames", {})
    if pf15:
        if opp_pid:
            data["opp_kills_at_15"] = opp_k15
            data["opp_deaths_at_15"] = opp_d15
            data["opp_assists_at_15"] = opp_a15
            data["opp_kills_on_me_at_15"] = opp_on_me15
            data["opp_kills_on_teammates_at_15"] = opp_on_team15
        apply_frame_snapshot(
            data,
            "15",
            frame_15,
            my_pid,
            opp_pid,
            my_team_pids,
            enemy_team_pids,
            role_to_pids,
        )

    if data["reached_31m"] and frame_31:
        data["kills_at_31"] = my_k31
        data["deaths_at_31"] = my_d31
        data["assists_at_31"] = my_a31
        data["team_kills_at_31"] = team_k31
        data["team_deaths_at_31"] = team_d31
        data["dragons_team_at_31"] = dragons_my31
        data["dragons_enemy_at_31"] = dragons_opp31
        data["barons_team_at_31"] = barons_my31
        data["barons_enemy_at_31"] = barons_opp31
        data["heralds_team_at_31"] = heralds_my31
        data["heralds_enemy_at_31"] = heralds_opp31
        data["voidgrubs_team_at_31"] = grubs_my31
        data["voidgrubs_enemy_at_31"] = grubs_opp31
        data["towers_team_at_31"] = towers_my31
        data["towers_enemy_at_31"] = towers_opp31
        data["inhibs_team_at_31"] = inhibs_my31
        data["inhibs_enemy_at_31"] = inhibs_opp31

        pf31 = frame_31.get("participantFrames", {})
        if pf31:
            if opp_pid:
                data["opp_kills_at_31"] = opp_k31
                data["opp_deaths_at_31"] = opp_d31
                data["opp_assists_at_31"] = opp_a31
                data["opp_kills_on_me_at_31"] = opp_on_me31
                data["opp_kills_on_teammates_at_31"] = opp_on_team31
            apply_frame_snapshot(
                data,
                "31",
                frame_31,
                my_pid,
                opp_pid,
                my_team_pids,
                enemy_team_pids,
                role_to_pids,
            )

    return data
