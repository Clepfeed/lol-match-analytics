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
        # Давление на линиях 0-15м
        "ally_jg_top_presence_15_pct": None,
        "ally_jg_mid_presence_15_pct": None,
        "ally_jg_bot_presence_15_pct": None,
        "enemy_jg_top_presence_15_pct": None,
        "enemy_jg_mid_presence_15_pct": None,
        "enemy_jg_bot_presence_15_pct": None,
        "ally_sup_top_presence_15_pct": None,
        "ally_sup_mid_presence_15_pct": None,
        "ally_sup_bot_presence_15_pct": None,
        "enemy_sup_top_presence_15_pct": None,
        "enemy_sup_mid_presence_15_pct": None,
        "enemy_sup_bot_presence_15_pct": None,
        "ally_jg_my_lane_presence_15_pct": None,
        "enemy_jg_my_lane_presence_15_pct": None,
        "ally_sup_my_lane_presence_15_pct": None,
        "enemy_sup_my_lane_presence_15_pct": None,
        "my_lane_support_balance_15_pct": None,
        "ally_jg_my_lane_kp_15": None,
        "enemy_jg_my_lane_kp_15": None,
        "ally_sup_my_lane_kp_15": None,
        "enemy_sup_my_lane_kp_15": None,
        "sup_roam_presence_15_pct": None,
        "sup_mid_top_presence_15_pct": None,
        "jg_lane_pressure_15_pct": None,
        # Процессные метрики
        "opp_cs_during_my_deaths": None,
        "opp_gold_during_my_deaths": None,
        "hoarding_1400g_minutes_pct": None,
        "recalls_estimated_count": None,
        "first_dragon_presence": None,
        "first_voidgrubs_presence": None,
        "enemy_half_presence_after_15_pct": None,
        "avg_dist_to_nearest_ally_after_15": None,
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


# ---------------------------------------------------------------------------
# Summoner's Rift geometry and new telemetry metrics
# ---------------------------------------------------------------------------

SR_MAP_CENTER_SUM = 14870
SR_BASE_BLUE = "BLUE_BASE"
SR_BASE_RED = "RED_BASE"
SR_BASE_ZONES = {SR_BASE_BLUE, SR_BASE_RED}
SR_LANE_ZONES = {"TOP", "MID", "BOT"}


def classify_sr_zone(x: float | None, y: float | None) -> str | None:
    """Classify a Summoner's Rift coordinate into a coarse map zone."""
    if x is None or y is None:
        return None
    if x <= 3800 and y <= 3800:
        return SR_BASE_BLUE
    if x >= 11000 and y >= 11000:
        return SR_BASE_RED
    if (x <= 3300 and y >= 4500) or (y >= 11500 and x <= 10500):
        return "TOP"
    if (y <= 3300 and x >= 4500) or (x >= 11500 and y <= 10500):
        return "BOT"
    if abs(x - y) <= 1850 and 3800 <= (x + y) / 2 <= 11000:
        return "MID"
    if abs(x + y - SR_MAP_CENTER_SUM) <= 1900:
        return "RIVER"
    return "JUNGLE"


def _frame_pos(pf: dict, pid: int | None) -> dict | None:
    if not pid:
        return None
    pos = (pf.get(str(pid)) or {}).get("position")
    if not isinstance(pos, dict):
        return None
    if pos.get("x") is None or pos.get("y") is None:
        return None
    return pos


def _xy_distance(ax: float, ay: float, bx: float, by: float) -> float:
    return math.hypot(ax - bx, ay - by)


def _actor_on_lane(
    pf: dict,
    actor_pid: int | None,
    lane_zone: str,
    laner_pid: int | None,
) -> bool | None:
    """Return whether actor is on a lane (corridor or within 2500 of laner).

    ``None`` means the actor has no position in this frame (not available).
    Base frames are never counted as lane presence.
    """
    actor_pos = _frame_pos(pf, actor_pid)
    if not actor_pos:
        return None
    ax, ay = actor_pos["x"], actor_pos["y"]
    zone = classify_sr_zone(ax, ay)
    if zone in SR_BASE_ZONES:
        return False
    if zone == lane_zone:
        return True
    if laner_pid:
        laner_pos = _frame_pos(pf, laner_pid)
        if laner_pos and _xy_distance(
            ax, ay, laner_pos["x"], laner_pos["y"]
        ) <= 2500:
            return True
    return False


def compute_lane_presence_metrics(
    frames: list[dict],
    role_to_pids: dict,
    my_pid: int,
    my_role: str | None,
    my_team_id: int,
    is_sr: bool,
    kill_records: list[dict],
) -> dict:
    """Support/jungler lane presence 2..14m and event-based lane KP."""
    result = {
        "ally_jg_top_presence_15_pct": None,
        "ally_jg_mid_presence_15_pct": None,
        "ally_jg_bot_presence_15_pct": None,
        "enemy_jg_top_presence_15_pct": None,
        "enemy_jg_mid_presence_15_pct": None,
        "enemy_jg_bot_presence_15_pct": None,
        "ally_sup_top_presence_15_pct": None,
        "ally_sup_mid_presence_15_pct": None,
        "ally_sup_bot_presence_15_pct": None,
        "enemy_sup_top_presence_15_pct": None,
        "enemy_sup_mid_presence_15_pct": None,
        "enemy_sup_bot_presence_15_pct": None,
        "ally_jg_my_lane_presence_15_pct": None,
        "enemy_jg_my_lane_presence_15_pct": None,
        "ally_sup_my_lane_presence_15_pct": None,
        "enemy_sup_my_lane_presence_15_pct": None,
        "my_lane_support_balance_15_pct": None,
        "ally_jg_my_lane_kp_15": None,
        "enemy_jg_my_lane_kp_15": None,
        "ally_sup_my_lane_kp_15": None,
        "enemy_sup_my_lane_kp_15": None,
        "sup_roam_presence_15_pct": None,
        "sup_mid_top_presence_15_pct": None,
        "jg_lane_pressure_15_pct": None,
    }
    if not is_sr or not frames:
        return result

    early_frames = [
        frame
        for frame in frames
        if 120_000 <= int(frame.get("timestamp", 0) or 0) < 900_000
    ]
    lane_defs = [
        ("top", "TOP", "TOP"),
        ("mid", "MID", "MID"),
        ("bot", "BOT", "BOTTOM"),
    ]
    actor_defs = [
        ("ally_jg", "JUNGLE", "my"),
        ("enemy_jg", "JUNGLE", "opp"),
        ("ally_sup", "SUPPORT", "my"),
        ("enemy_sup", "SUPPORT", "opp"),
    ]

    for actor_key, role_key, side in actor_defs:
        actor_pid = (role_to_pids.get(role_key) or {}).get(side)
        if not actor_pid:
            continue
        for lane_key, lane_zone, lane_role in lane_defs:
            laner_pid = (role_to_pids.get(lane_role) or {}).get(side)
            available = 0
            present = 0
            for frame in early_frames:
                pf = frame.get("participantFrames") or {}
                on_lane = _actor_on_lane(
                    pf, actor_pid, lane_zone, laner_pid
                )
                if on_lane is None:
                    continue
                available += 1
                if on_lane:
                    present += 1
            if available:
                result[f"{actor_key}_{lane_key}_presence_15_pct"] = round(
                    present / available * 100, 2
                )

    # Self roam / pressure metrics. Denominator is always all available
    # frames 2..14m where the player has a position, matching the
    # ally_sup_* / ally_jg_* presence metrics above.
    my_available = 0
    my_roam = 0
    my_mid_top = 0
    my_lane_pressure = 0
    bot_laner_pid = (role_to_pids.get("BOTTOM") or {}).get("my")
    mid_laner_pid = (role_to_pids.get("MID") or {}).get("my")
    top_laner_pid = (role_to_pids.get("TOP") or {}).get("my")
    for frame in early_frames:
        pf = frame.get("participantFrames") or {}
        my_pos = _frame_pos(pf, my_pid)
        if not my_pos:
            continue
        my_available += 1
        mx, my = my_pos["x"], my_pos["y"]
        zone = classify_sr_zone(mx, my)
        in_base = zone in SR_BASE_ZONES
        if my_role == "SUPPORT":
            on_bot = (not in_base) and (
                zone == "BOT"
                or (
                    bot_laner_pid
                    and _frame_pos(pf, bot_laner_pid)
                    and _xy_distance(
                        mx,
                        my,
                        _frame_pos(pf, bot_laner_pid)["x"],
                        _frame_pos(pf, bot_laner_pid)["y"],
                    )
                    <= 2500
                )
            )
            on_mid = _actor_on_lane(
                pf, my_pid, "MID", mid_laner_pid
            )
            on_top = _actor_on_lane(
                pf, my_pid, "TOP", top_laner_pid
            )
            if not in_base and not on_bot:
                my_roam += 1
            if on_mid or on_top:
                my_mid_top += 1
        elif my_role == "JUNGLE":
            if not in_base and zone in SR_LANE_ZONES:
                my_lane_pressure += 1
    if my_available:
        if my_role == "SUPPORT":
            result["sup_roam_presence_15_pct"] = round(
                my_roam / my_available * 100, 2
            )
            result["sup_mid_top_presence_15_pct"] = round(
                my_mid_top / my_available * 100, 2
            )
        if my_role == "JUNGLE":
            result["jg_lane_pressure_15_pct"] = round(
                my_lane_pressure / my_available * 100, 2
            )

    # Event-based lane KP up to 15:00 (laners only). The *_my_lane_presence
    # fields mirror the corresponding frame-based *_top/mid/bot_presence
    # value exactly, so both views never disagree.
    if my_role in ("TOP", "MID", "BOTTOM"):
        my_lane_zone = {"TOP": "TOP", "MID": "MID", "BOTTOM": "BOT"}[my_role]
        my_lane_key = {"TOP": "top", "MID": "mid", "BOTTOM": "bot"}[my_role]
        lane_kills = []
        for kill in kill_records:
            ts = int(kill.get("timestamp", 0) or 0)
            if ts > 900_000:
                continue
            pos = kill.get("position")
            if not isinstance(pos, dict):
                continue
            if classify_sr_zone(pos.get("x"), pos.get("y")) == my_lane_zone:
                lane_kills.append(kill)
        for actor_key, role_key, side in actor_defs:
            actor_pid = (role_to_pids.get(role_key) or {}).get(side)
            count = 0
            if actor_pid:
                for kill in lane_kills:
                    if kill.get("killerId") == actor_pid or actor_pid in (
                        kill.get("assistingParticipantIds") or []
                    ):
                        count += 1
            result[f"{actor_key}_my_lane_kp_15"] = count
            result[f"{actor_key}_my_lane_presence_15_pct"] = result[
                f"{actor_key}_{my_lane_key}_presence_15_pct"
            ]
        balance_values = [
            result["ally_jg_my_lane_presence_15_pct"],
            result["ally_sup_my_lane_presence_15_pct"],
            result["enemy_jg_my_lane_presence_15_pct"],
            result["enemy_sup_my_lane_presence_15_pct"],
        ]
        if all(value is not None for value in balance_values):
            result["my_lane_support_balance_15_pct"] = round(
                (balance_values[0] + balance_values[1])
                - (balance_values[2] + balance_values[3]),
                2,
            )
    return result


def _death_windows(
    frames: list[dict], kill_records: list[dict], my_pid: int
) -> list[tuple[int, int]]:
    """Approximate death intervals [death_ts, respawn_ts) from timeline frames."""
    windows: list[tuple[int, int]] = []
    for kill in kill_records:
        if kill.get("victimId") != my_pid:
            continue
        ts = int(kill.get("timestamp", 0) or 0)
        pos = kill.get("position") or {}
        dx, dy = pos.get("x"), pos.get("y")
        end = None
        if dx is not None and dy is not None:
            for frame in frames:
                fts = int(frame.get("timestamp", 0) or 0)
                if fts <= ts:
                    continue
                my_pos = _frame_pos(
                    frame.get("participantFrames") or {}, my_pid
                )
                if not my_pos:
                    continue
                if _xy_distance(
                    my_pos["x"], my_pos["y"], dx, dy
                ) > 300:
                    end = fts
                    break
        if end is None:
            end = ts + 30_000
        windows.append((ts, end))
    return windows


def _estimate_recalls(
    frames: list[dict],
    events: list[dict],
    kill_records: list[dict],
    my_pid: int,
    my_team_id: int,
) -> int:
    """Estimate recalls/resets after 90s from base frames + purchase clusters."""
    windows = _death_windows(frames, kill_records, my_pid)

    def is_dead(ts: int) -> bool:
        return any(start <= ts < end for start, end in windows)

    base_zone = SR_BASE_BLUE if my_team_id == 100 else SR_BASE_RED
    intervals: list[tuple[int, int]] = []

    current: tuple[int, int, int] | None = None
    for idx, frame in enumerate(frames):
        ts = int(frame.get("timestamp", 0) or 0)
        if ts <= 90_000:
            continue
        my_pos = _frame_pos(frame.get("participantFrames") or {}, my_pid)
        in_base = False
        if my_pos and not is_dead(ts):
            in_base = (
                classify_sr_zone(my_pos["x"], my_pos["y"]) == base_zone
            )
        if in_base:
            if current is not None and current[2] == idx - 1:
                current = (current[0], ts, idx)
            else:
                if current is not None:
                    intervals.append((current[0], current[1]))
                current = (ts, ts, idx)
        elif current is not None:
            intervals.append((current[0], current[1]))
            current = None
    if current is not None:
        intervals.append((current[0], current[1]))

    purchases = sorted(
        int(event.get("timestamp", 0) or 0)
        for event in events
        if event.get("type") == "ITEM_PURCHASED"
        and event.get("participantId") == my_pid
        and int(event.get("timestamp", 0) or 0) > 90_000
        and not is_dead(int(event.get("timestamp", 0) or 0))
    )
    cluster_start = None
    last_ts = None
    for ts in purchases:
        if cluster_start is None:
            cluster_start = ts
            last_ts = ts
        elif ts - last_ts >= 45_000:
            intervals.append((cluster_start, last_ts))
            cluster_start = ts
            last_ts = ts
        else:
            last_ts = ts
    if cluster_start is not None:
        intervals.append((cluster_start, last_ts))

    if not intervals:
        return 0
    intervals.sort()
    merged: list[tuple[int, int]] = []
    cur_start, cur_end = intervals[0]
    for start, end in intervals[1:]:
        if start <= cur_end + 45_000:
            cur_end = max(cur_end, end)
        else:
            merged.append((cur_start, cur_end))
            cur_start, cur_end = start, end
    merged.append((cur_start, cur_end))
    return len(merged)


def _first_objective_presence(
    events: list[dict],
    lookup: FrameLookup,
    my_pid: int,
    predicate,
) -> bool | None:
    candidates = [
        event
        for event in events
        if event.get("type") == "ELITE_MONSTER_KILL" and predicate(event)
    ]
    if not candidates:
        return None
    event = min(
        candidates, key=lambda item: int(item.get("timestamp", 0) or 0)
    )
    if event.get("killerId") == my_pid or my_pid in (
        event.get("assistingParticipantIds") or []
    ):
        return True
    pos = event.get("position") or {}
    ex, ey = pos.get("x"), pos.get("y")
    if ex is None or ey is None:
        return False
    ts = int(event.get("timestamp", 0) or 0)
    frame = lookup.nearest(ts, tolerance_ms=FRAME_MATCH_TOLERANCE_MS)
    if frame is None:
        frame = lookup.nearest(ts, tolerance_ms=None)
    if frame is None:
        return False
    my_pos = _frame_pos(frame.get("participantFrames") or {}, my_pid)
    if not my_pos:
        return False
    return _xy_distance(my_pos["x"], my_pos["y"], ex, ey) <= 3500


def _estimate_death_intervals(
    kill_records: list[dict],
    lookup: FrameLookup,
    my_pid: int,
    total_time_spent_dead: int | None,
) -> list[tuple[int, int]]:
    """Estimate merged death intervals [death_ts, respawn_ts) in ms.

    Respawn time is estimated from the champion level at death
    (``6 + 2.5 * level`` seconds) and then proportionally scaled so the
    total estimated dead time matches ``totalTimeSpentDead`` when available.
    """
    deaths = sorted(
        int(kill.get("timestamp", 0) or 0)
        for kill in kill_records
        if kill.get("victimId") == my_pid
    )
    if not deaths:
        return []

    raw: list[tuple[int, float]] = []
    for ts in deaths:
        frame = lookup.at_or_before(ts)
        level = 1
        if frame is not None:
            my_pf = (frame.get("participantFrames") or {}).get(
                str(my_pid)
            ) or {}
            try:
                level = int(my_pf.get("level", 1) or 1)
            except (TypeError, ValueError):
                level = 1
        respawn_sec = 6.0 + 2.5 * max(1, level)
        raw.append((ts, respawn_sec))

    total_raw = sum(sec for _, sec in raw)
    scale = 1.0
    if (
        total_time_spent_dead is not None
        and total_time_spent_dead > 0
        and total_raw > 0
    ):
        scale = total_time_spent_dead / total_raw
        scale = max(0.1, min(10.0, scale))

    intervals: list[tuple[int, int]] = []
    for ts, sec in raw:
        end = ts + int(round(sec * scale * 1000))
        if end > ts:
            intervals.append((ts, end))
    intervals.sort()
    merged: list[tuple[int, int]] = []
    for start, end in intervals:
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def compute_process_metrics(
    frames: list[dict],
    events: list[dict],
    kill_records: list[dict],
    lookup: FrameLookup,
    my_pid: int,
    opp_pid: int | None,
    my_team_pids: set[int],
    my_team_id: int,
    is_sr: bool,
    total_time_spent_dead: int | None = None,
) -> dict:
    result = {
        "opp_cs_during_my_deaths": None,
        "opp_gold_during_my_deaths": None,
        "hoarding_1400g_minutes_pct": None,
        "recalls_estimated_count": None,
        "first_dragon_presence": None,
        "first_voidgrubs_presence": None,
        "enemy_half_presence_after_15_pct": None,
        "avg_dist_to_nearest_ally_after_15": None,
    }
    if not frames:
        return result

    # Opponent CS/gold gained during my deaths, weighted by the exact
    # overlap of each death interval with each minute frame interval.
    if opp_pid is not None:
        death_intervals = _estimate_death_intervals(
            kill_records, lookup, my_pid, total_time_spent_dead
        )
        if not death_intervals:
            result["opp_cs_during_my_deaths"] = 0
            result["opp_gold_during_my_deaths"] = 0
        else:
            cs_sum = 0.0
            gold_sum = 0.0
            for idx in range(len(lookup.frames) - 1):
                t0 = lookup.timestamps[idx]
                t1 = lookup.timestamps[idx + 1]
                interval_ms = t1 - t0
                if interval_ms <= 0:
                    continue
                overlap_ms = 0
                for death_start, death_end in death_intervals:
                    if death_end <= t0:
                        continue
                    if death_start >= t1:
                        break
                    overlap_ms += max(
                        0,
                        min(death_end, t1) - max(death_start, t0),
                    )
                if overlap_ms <= 0:
                    continue
                fraction = min(1.0, overlap_ms / interval_ms)
                pf_before = (
                    lookup.frames[idx].get("participantFrames") or {}
                )
                pf_after = (
                    lookup.frames[idx + 1].get("participantFrames") or {}
                )
                opp_before = pf_before.get(str(opp_pid)) or {}
                opp_after = pf_after.get(str(opp_pid)) or {}
                cs_before = int(opp_before.get("minionsKilled", 0) or 0) + int(
                    opp_before.get("jungleMinionsKilled", 0) or 0
                )
                cs_after = int(opp_after.get("minionsKilled", 0) or 0) + int(
                    opp_after.get("jungleMinionsKilled", 0) or 0
                )
                gold_before = int(opp_before.get("totalGold", 0) or 0)
                gold_after = int(opp_after.get("totalGold", 0) or 0)
                cs_sum += max(0, cs_after - cs_before) * fraction
                gold_sum += max(0, gold_after - gold_before) * fraction
            result["opp_cs_during_my_deaths"] = round(cs_sum, 1)
            result["opp_gold_during_my_deaths"] = round(gold_sum, 1)

    # Hoarding: share of 5..25m frames with currentGold >= 1400
    hoard_frames = 0
    hoard_hit = 0
    for frame in frames:
        ts = int(frame.get("timestamp", 0) or 0)
        if ts < 300_000 or ts > 1_500_000:
            continue
        my_pf = (frame.get("participantFrames") or {}).get(str(my_pid))
        if not my_pf:
            continue
        hoard_frames += 1
        if int(my_pf.get("currentGold", 0) or 0) >= 1400:
            hoard_hit += 1
    if hoard_frames:
        result["hoarding_1400g_minutes_pct"] = round(
            hoard_hit / hoard_frames * 100, 2
        )

    if not is_sr:
        return result

    result["recalls_estimated_count"] = _estimate_recalls(
        frames, events, kill_records, my_pid, my_team_id
    )
    result["first_dragon_presence"] = _first_objective_presence(
        events,
        lookup,
        my_pid,
        lambda event: event.get("monsterType") == "DRAGON",
    )
    result["first_voidgrubs_presence"] = _first_objective_presence(
        events,
        lookup,
        my_pid,
        lambda event: event.get("monsterType") == "HORDE"
        or "HORDE" in (event.get("monsterSubType") or ""),
    )

    enemy_half_frames = 0
    enemy_half_hit = 0
    ally_distances: list[float] = []
    for frame in frames:
        ts = int(frame.get("timestamp", 0) or 0)
        if ts <= 900_000:
            continue
        pf = frame.get("participantFrames") or {}
        my_pos = _frame_pos(pf, my_pid)
        if not my_pos:
            continue
        mx, my = my_pos["x"], my_pos["y"]
        zone = classify_sr_zone(mx, my)
        if zone in SR_BASE_ZONES:
            continue
        enemy_half_frames += 1
        if (my_team_id == 100 and mx + my > SR_MAP_CENTER_SUM) or (
            my_team_id != 100 and mx + my < SR_MAP_CENTER_SUM
        ):
            enemy_half_hit += 1
        distances = []
        for pid in my_team_pids:
            if pid == my_pid:
                continue
            ally_pos = _frame_pos(pf, pid)
            if not ally_pos:
                continue
            if classify_sr_zone(ally_pos["x"], ally_pos["y"]) in SR_BASE_ZONES:
                continue
            distances.append(
                _xy_distance(mx, my, ally_pos["x"], ally_pos["y"])
            )
        if distances:
            ally_distances.append(min(distances))
    if enemy_half_frames:
        result["enemy_half_presence_after_15_pct"] = round(
            enemy_half_hit / enemy_half_frames * 100, 2
        )
    if ally_distances:
        result["avg_dist_to_nearest_ally_after_15"] = round(
            sum(ally_distances) / len(ally_distances), 1
        )
    return result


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
    my_role: str | None = None,
    is_sr: bool = True,
    total_time_spent_dead: int | None = None,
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
    data.update(
        compute_lane_presence_metrics(
            lookup.frames,
            role_to_pids,
            my_pid,
            my_role,
            my_team_id,
            is_sr,
            kill_records,
        )
    )
    data.update(
        compute_process_metrics(
            lookup.frames,
            events,
            kill_records,
            lookup,
            my_pid,
            opp_pid,
            my_team_pids,
            my_team_id,
            is_sr,
            total_time_spent_dead,
        )
    )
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
