"""Row building, export writes and the shared match download pipeline."""

from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import time

import pandas as pd

from .riot_api import CACHE_DIR, get_cached_json
from .schema import (
    BASE_EXPORT_COLUMNS,
    EXPORT_COLUMNS,
    order_match_row,
    validate_row_columns,
)
from .timeline import (
    QUEUE_NAMES,
    ROLE_MAP,
    SPELL_MAP,
    SR_ALL_QUEUES,
    format_duration,
    parse_timeline_extended,
)

OUTPUT_DIR = Path("exports")
BACKUP_DIR = Path("backups")
BACKUP_EVERY_N_MATCHES = 25

def resolve_output_filename(
    base_name: str,
    output_dir: Path = OUTPUT_DIR,
    force_timestamp: bool = False,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    clean_name = base_name.replace(".csv", "").replace(".xlsx", "").strip()
    csv_path = output_dir / f"{clean_name}.csv"
    xlsx_path = output_dir / f"{clean_name}.xlsx"

    if force_timestamp or csv_path.exists() or xlsx_path.exists():
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return output_dir / f"{clean_name}_{timestamp}"
    return output_dir / clean_name


def resolve_duration_seconds(info: dict) -> int:
    raw_duration = info.get("gameDuration", 0) or 0
    return raw_duration // 1000 if raw_duration > 15000 else raw_duration


def build_role_to_pids(
    participants: list[dict], my_team_id: int, is_sr: bool
) -> dict:
    role_to_pids = {}
    if not is_sr:
        return role_to_pids
    role_to_pids = {
        role: {"my": None, "opp": None}
        for role in ["TOP", "JUNGLE", "MID", "BOTTOM", "SUPPORT"]
    }
    for participant in participants:
        p_pos = ROLE_MAP.get(
            participant.get("teamPosition")
            or participant.get("individualPosition")
            or "",
            "",
        )
        if p_pos in role_to_pids:
            side = (
                "my"
                if participant["teamId"] == my_team_id
                else "opp"
            )
            role_to_pids[p_pos][side] = participant["participantId"]
    return role_to_pids


def _challenge_value(
    challenges: dict,
    key: str,
    *,
    as_bool: bool = False,
    percent_from_fraction: bool = False,
    default_if_present=None,
    digits: int | None = None,
):
    """Read a Challenges field safely.

    Riot omits zero-valued challenge keys. When the ``challenges`` dict is
    present but the key is missing, return ``default_if_present`` (False/0/0.0)
    instead of None. When the whole dict is absent/empty, keep None.
    """
    if not isinstance(challenges, dict) or not challenges:
        return None
    if key not in challenges or challenges.get(key) is None:
        return default_if_present
    value = challenges.get(key)
    if as_bool:
        return bool(value)
    if percent_from_fraction:
        try:
            number = float(value)
        except (TypeError, ValueError):
            return default_if_present
        if 0 <= number <= 1:
            number *= 100
        return round(number, 2 if digits is None else digits)
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if isinstance(value, float) or digits is not None:
            return round(
                float(value), digits if digits is not None else 2
            )
        return value
    return value


def extract_primary_perk_id(me: dict):
    styles = (me.get("perks") or {}).get("styles") or []
    if not styles:
        return None
    selections = styles[0].get("selections") or []
    if not selections:
        return None
    return selections[0].get("perk")


def calculate_tilt_metrics(rows: list[dict]) -> list[dict]:
    if not rows:
        return rows

    rows_sorted = sorted(rows, key=lambda x: x["game_start_timestamp"])
    current_session_num = 1
    last_game_end_ts = None

    for i, row in enumerate(rows_sorted):
        start_ts = row["game_start_timestamp"]
        duration_ms = row["duration_seconds"] * 1000
        end_ts = start_ts + duration_ms

        if last_game_end_ts is None:
            row["minutes_since_last_game"] = None
            row["game_number_in_session"] = 1
        else:
            diff_minutes = round((start_ts - last_game_end_ts) / (1000 * 60), 1)
            if diff_minutes > 150:
                current_session_num = 1
                row["minutes_since_last_game"] = None
            else:
                current_session_num += 1
                row["minutes_since_last_game"] = max(0.0, diff_minutes)

            row["game_number_in_session"] = current_session_num

        last_game_end_ts = end_ts

    final_rows = sorted(
        rows_sorted, key=lambda x: x["game_start_timestamp"], reverse=True
    )
    return [
        order_match_row(row, EXPORT_COLUMNS) for row in final_rows
    ]


def build_match_row(
    match_id: str,
    match_data: dict,
    timeline_data: dict | None,
    my_puuid: str,
    item_prices: dict,
    runes_map: dict,
) -> dict | None:
    """Build one flat export row from Match-v5 + Timeline-v5 payloads."""
    if not match_data or "info" not in match_data:
        return None

    info = match_data["info"]
    participants = info.get("participants", [])
    me = next(
        (p for p in participants if p.get("puuid") == my_puuid), None
    )
    if not me:
        return None

    qid = info.get("queueId", 0)
    start_ts = info.get(
        "gameStartTimestamp", info.get("gameCreation", 0)
    )
    duration_sec = resolve_duration_seconds(info)
    duration_min = max(0.1, duration_sec / 60)

    my_team_id = me["teamId"]
    my_team_players = [
        p for p in participants if p["teamId"] == my_team_id
    ]
    enemy_team_players = [
        p for p in participants if p["teamId"] != my_team_id
    ]

    my_team_pids = {p["participantId"] for p in my_team_players}
    enemy_team_pids = {p["participantId"] for p in enemy_team_players}
    my_pid = me["participantId"]

    enemy_jungler = next(
        (
            p
            for p in enemy_team_players
            if (p.get("teamPosition") or p.get("individualPosition"))
            == "JUNGLE"
        ),
        None,
    )
    enemy_jg_pid = enemy_jungler["participantId"] if enemy_jungler else None

    team_total_kills = sum(p["kills"] for p in my_team_players)
    team_total_damage = sum(
        p.get("totalDamageDealtToChampions", 0) for p in my_team_players
    )
    team_total_damage_taken = sum(
        p.get("totalDamageTaken", 0) for p in my_team_players
    )
    team_total_gold = sum(p.get("goldEarned", 0) for p in my_team_players)

    my_damage = me.get("totalDamageDealtToChampions", 0)
    my_dmg_taken = me.get("totalDamageTaken", 0)
    my_gold = me.get("goldEarned", 0)
    my_cs = me.get("totalMinionsKilled", 0) + me.get(
        "neutralMinionsKilled", 0
    )

    raw_pos = me.get("teamPosition") or me.get("individualPosition") or ""
    clean_role = ROLE_MAP.get(raw_pos, "UNKNOWN")
    is_sr = qid in SR_ALL_QUEUES

    role_to_pids = build_role_to_pids(participants, my_team_id, is_sr)
    opp_pid = (
        role_to_pids.get(clean_role, {}).get("opp") if is_sr else None
    )
    opponent = (
        next(
            (
                p
                for p in enemy_team_players
                if p.get("participantId") == opp_pid
            ),
            None,
        )
        if opp_pid
        else None
    )
    if opponent is None:
        opp_pid = None

    challenges = me.get("challenges") or {}
    dead_time_seconds = int(me.get("totalTimeSpentDead", 0) or 0)
    dead_time_pct = round(
        dead_time_seconds / max(1, duration_sec) * 100, 2
    )
    t_stats = parse_timeline_extended(
        timeline_data or {},
        my_pid,
        opp_pid,
        enemy_jg_pid,
        my_team_pids,
        enemy_team_pids,
        role_to_pids,
        duration_sec,
        item_prices,
        my_team_id=my_team_id,
        my_role=clean_role,
        is_sr=is_sr,
        total_time_spent_dead=dead_time_seconds,
    )

    primary_perk_id = extract_primary_perk_id(me)
    primary_rune_name = runes_map.get(
        primary_perk_id, str(primary_perk_id)
    )

    date_utc = datetime.fromtimestamp(
        start_ts / 1000, tz=timezone.utc
    ).strftime("%Y-%m-%d %H:%M")
    date_local = (
        datetime.fromtimestamp(start_ts / 1000, tz=timezone.utc)
        .astimezone()
        .strftime("%Y-%m-%d %H:%M")
    )
    patch_version = ".".join(info.get("gameVersion", "").split(".")[:2])

    s1 = SPELL_MAP.get(
        me.get("summoner1Id", 0), str(me.get("summoner1Id", 0))
    )
    s2 = SPELL_MAP.get(
        me.get("summoner2Id", 0), str(me.get("summoner2Id", 0))
    )
    queue_name = QUEUE_NAMES.get(qid, f"Custom/Other ({qid})")

    row = {
        "match_id": match_id,
        "match_date_utc": date_utc,
        "match_date_local": date_local,
        "game_start_timestamp": start_ts,
        "patch": patch_version,
        "queue_name": queue_name,
        "queue_id": qid,
        "game_mode": info.get("gameMode", "CLASSIC"),
        "side": "Blue" if my_team_id == 100 else "Red",
        "duration_formatted": format_duration(duration_sec),
        "duration_seconds": int(duration_sec),
        "win": bool(me["win"]),
        "champion": me["championName"],
        "position": clean_role,
        "primary_rune": primary_rune_name,
        "summoner_spell_1": s1,
        "summoner_spell_2": s2,
        "summoner_spells": f"{s1} + {s2}",
        # KDA
        "kills": int(me["kills"]),
        "deaths": int(me["deaths"]),
        "assists": int(me["assists"]),
        "kda": round(
            (me["kills"] + me["assists"]) / max(1, me["deaths"]), 2
        ),
        "kill_participation_pct": round(
            ((me["kills"] + me["assists"]) / max(1, team_total_kills)) * 100,
            2,
        ),
        # Смерти и критические ошибки
        "first_death_timestamp": t_stats["first_death_timestamp"],
        "first_death_seconds": t_stats["first_death_seconds"],
        "deaths_before_objective_60s": t_stats[
            "deaths_before_objective_60s"
        ],
        "isolated_deaths": t_stats["isolated_deaths"],
        "solo_deaths": t_stats["solo_deaths"],
        "solo_kills": int(me.get("challenges", {}).get("soloKills", 0)),
        "first_blood_kill": bool(me.get("firstBloodKill", False)),
        "first_blood_assist": bool(me.get("firstBloodAssist", False)),
        "first_blood_victim": t_stats["first_blood_victim"],
        "deaths_by_enemy_jungler_at_15": t_stats[
            "deaths_by_enemy_jungler_at_15"
        ],
        # Шатдауны и бэки
        "gold_unspent_at_death_avg": t_stats["gold_unspent_at_death_avg"],
        "bounties_collected": t_stats["bounties_collected"],
        "bounties_given": t_stats["bounties_given"],
        # Командные баунти (киллы)
        "team_kill_bounties_total": t_stats["team_kill_bounties_total"],
        "teammates_bounties_total": t_stats["teammates_bounties_total"],
        "teammates_bounties_with_me": t_stats["teammates_bounties_with_me"],
        "teammates_bounties_without_me": t_stats[
            "teammates_bounties_without_me"
        ],
        "team_bounties_with_me": t_stats["team_bounties_with_me"],
        "team_bounties_without_me": t_stats["team_bounties_without_me"],
        "team_bounties_presence_pct": t_stats["team_bounties_presence_pct"],
        "team_kill_bounties_count": t_stats["team_kill_bounties_count"],
        "teammates_bounties_with_me_count": t_stats[
            "teammates_bounties_with_me_count"
        ],
        "teammates_bounties_without_me_count": t_stats[
            "teammates_bounties_without_me_count"
        ],
        # Командные баунти (объекты)
        "team_objective_bounties_total": t_stats[
            "team_objective_bounties_total"
        ],
        "team_bounties_total": t_stats["team_bounties_total"],
        # Пластины и строения
        "turret_plates_taken": int(
            me.get("challenges", {}).get("turretPlatesTaken", 0)
        ),
        "opp_turret_plates_taken": int(
            opponent.get("challenges", {}).get("turretPlatesTaken", 0)
        )
        if opponent
        else None,
        "first_tower_kill": bool(me.get("firstTowerKill", False)),
        "first_tower_assist": bool(me.get("firstTowerAssist", False)),
        "damage_to_turrets": int(
            me.get(
                "damageDealtToBuildings",
                me.get("damageDealtToTurrets", 0),
            )
        ),
        # Эффективность выживания и урон
        "damage_to_champions": int(my_damage),
        "team_damage_pct": round(
            (my_damage / max(1, team_total_damage)) * 100, 2
        ),
        "damage_taken_pct": round(
            (my_dmg_taken / max(1, team_total_damage_taken)) * 100, 2
        ),
        "damage_self_mitigated": int(me.get("damageSelfMitigated", 0)),
        "total_cc_dealt_sec": int(me.get("totalTimeCCDealt", 0)),
        "time_ccing_others": int(me.get("timeCCingOthers", 0)),
        # Тайминги спайков
        "level_6_timestamp": t_stats["level_6_timestamp"],
        "level_6_seconds": t_stats["level_6_seconds"],
        "item_1_completed_timestamp": t_stats["item_1_completed_timestamp"],
        "item_2_completed_timestamp": t_stats["item_2_completed_timestamp"],
        "item_1_time_diff_vs_opp": t_stats["item_1_time_diff_vs_opp"],
        "item_1_time_diff_vs_opp_sec": t_stats[
            "item_1_time_diff_vs_opp_sec"
        ],
        # 8 предметов
        "item0": me.get("item0", 0),
        "item1": me.get("item1", 0),
        "item2": me.get("item2", 0),
        "item3": me.get("item3", 0),
        "item4": me.get("item4", 0),
        "item5": me.get("item5", 0),
        "item6": me.get("item6", 0),
        "item7": me.get("item7", 0),
        # Вижен
        "vision_score": int(me.get("visionScore", 0)),
        "control_wards_bought": int(
            me.get("visionWardsBoughtInGame", 0)
        ),
        "wards_cleared": int(me.get("wardsKilled", 0)),
        "wards_placed": int(me.get("wardsPlaced", 0)),
        # Экономика
        "gold_earned": int(my_gold),
        "team_gold_pct": round(
            (my_gold / max(1, team_total_gold)) * 100, 2
        ),
        "gpm": round(my_gold / duration_min, 1),
        "cs": int(my_cs),
        "cspm": round(my_cs / duration_min, 2),
        # Срез 15 минут
        "lane_opponent": opponent["championName"] if opponent else None,
        "kills_at_15": t_stats["kills_at_15"],
        "deaths_at_15": t_stats["deaths_at_15"],
        "assists_at_15": t_stats["assists_at_15"],
        "opp_kills_at_15": t_stats["opp_kills_at_15"],
        "opp_deaths_at_15": t_stats["opp_deaths_at_15"],
        "opp_assists_at_15": t_stats["opp_assists_at_15"],
        "opp_kills_on_me_at_15": t_stats["opp_kills_on_me_at_15"],
        "opp_kills_on_teammates_at_15": t_stats[
            "opp_kills_on_teammates_at_15"
        ],
        "gold_diff_at_15": t_stats["gold_diff_at_15"],
        "cs_diff_at_15": t_stats["cs_diff_at_15"],
        "level_diff_at_15": t_stats["level_diff_at_15"],
        "team_kills_at_15": t_stats["team_kills_at_15"],
        "team_deaths_at_15": t_stats["team_deaths_at_15"],
        "team_gold_diff_at_15": t_stats["team_gold_diff_at_15"],
        "top_gold_diff_at_15": t_stats["top_gold_diff_at_15"],
        "jungle_gold_diff_at_15": t_stats["jungle_gold_diff_at_15"],
        "mid_gold_diff_at_15": t_stats["mid_gold_diff_at_15"],
        "bottom_gold_diff_at_15": t_stats["bottom_gold_diff_at_15"],
        "support_gold_diff_at_15": t_stats["support_gold_diff_at_15"],
        # Срез 31 минута
        "reached_31m": t_stats["reached_31m"],
        "kills_at_31": t_stats["kills_at_31"],
        "deaths_at_31": t_stats["deaths_at_31"],
        "assists_at_31": t_stats["assists_at_31"],
        "opp_kills_at_31": t_stats["opp_kills_at_31"],
        "opp_deaths_at_31": t_stats["opp_deaths_at_31"],
        "opp_assists_at_31": t_stats["opp_assists_at_31"],
        "opp_kills_on_me_at_31": t_stats["opp_kills_on_me_at_31"],
        "opp_kills_on_teammates_at_31": t_stats[
            "opp_kills_on_teammates_at_31"
        ],
        "cs_at_31": t_stats["cs_at_31"],
        "gold_at_31": t_stats["gold_at_31"],
        "level_at_31": t_stats["level_at_31"],
        "gold_diff_at_31": t_stats["gold_diff_at_31"],
        "cs_diff_at_31": t_stats["cs_diff_at_31"],
        "level_diff_at_31": t_stats["level_diff_at_31"],
        "team_kills_at_31": t_stats["team_kills_at_31"],
        "team_deaths_at_31": t_stats["team_deaths_at_31"],
        "team_gold_diff_at_31": t_stats["team_gold_diff_at_31"],
        "top_gold_diff_at_31": t_stats["top_gold_diff_at_31"],
        "jungle_gold_diff_at_31": t_stats["jungle_gold_diff_at_31"],
        "mid_gold_diff_at_31": t_stats["mid_gold_diff_at_31"],
        "bottom_gold_diff_at_31": t_stats["bottom_gold_diff_at_31"],
        "support_gold_diff_at_31": t_stats["support_gold_diff_at_31"],
        "dragons_team_at_31": t_stats["dragons_team_at_31"],
        "dragons_enemy_at_31": t_stats["dragons_enemy_at_31"],
        "barons_team_at_31": t_stats["barons_team_at_31"],
        "barons_enemy_at_31": t_stats["barons_enemy_at_31"],
        "heralds_team_at_31": t_stats["heralds_team_at_31"],
        "heralds_enemy_at_31": t_stats["heralds_enemy_at_31"],
        "voidgrubs_team_at_31": t_stats["voidgrubs_team_at_31"],
        "voidgrubs_enemy_at_31": t_stats["voidgrubs_enemy_at_31"],
        "towers_team_at_31": t_stats["towers_team_at_31"],
        "towers_enemy_at_31": t_stats["towers_enemy_at_31"],
        "inhibs_team_at_31": t_stats["inhibs_team_at_31"],
        "inhibs_enemy_at_31": t_stats["inhibs_enemy_at_31"],
        # Составы
        "my_team": ", ".join(
            [p["championName"] for p in my_team_players]
        ),
        "enemy_team": ", ".join(
            [p["championName"] for p in enemy_team_players]
        ),
        # Давление на линиях 0-15м
        "ally_jg_top_presence_15_pct": t_stats[
            "ally_jg_top_presence_15_pct"
        ],
        "ally_jg_mid_presence_15_pct": t_stats[
            "ally_jg_mid_presence_15_pct"
        ],
        "ally_jg_bot_presence_15_pct": t_stats[
            "ally_jg_bot_presence_15_pct"
        ],
        "enemy_jg_top_presence_15_pct": t_stats[
            "enemy_jg_top_presence_15_pct"
        ],
        "enemy_jg_mid_presence_15_pct": t_stats[
            "enemy_jg_mid_presence_15_pct"
        ],
        "enemy_jg_bot_presence_15_pct": t_stats[
            "enemy_jg_bot_presence_15_pct"
        ],
        "ally_sup_top_presence_15_pct": t_stats[
            "ally_sup_top_presence_15_pct"
        ],
        "ally_sup_mid_presence_15_pct": t_stats[
            "ally_sup_mid_presence_15_pct"
        ],
        "ally_sup_bot_presence_15_pct": t_stats[
            "ally_sup_bot_presence_15_pct"
        ],
        "enemy_sup_top_presence_15_pct": t_stats[
            "enemy_sup_top_presence_15_pct"
        ],
        "enemy_sup_mid_presence_15_pct": t_stats[
            "enemy_sup_mid_presence_15_pct"
        ],
        "enemy_sup_bot_presence_15_pct": t_stats[
            "enemy_sup_bot_presence_15_pct"
        ],
        "ally_jg_my_lane_presence_15_pct": t_stats[
            "ally_jg_my_lane_presence_15_pct"
        ],
        "enemy_jg_my_lane_presence_15_pct": t_stats[
            "enemy_jg_my_lane_presence_15_pct"
        ],
        "ally_sup_my_lane_presence_15_pct": t_stats[
            "ally_sup_my_lane_presence_15_pct"
        ],
        "enemy_sup_my_lane_presence_15_pct": t_stats[
            "enemy_sup_my_lane_presence_15_pct"
        ],
        "my_lane_support_balance_15_pct": t_stats[
            "my_lane_support_balance_15_pct"
        ],
        "ally_jg_my_lane_kp_15": t_stats["ally_jg_my_lane_kp_15"],
        "enemy_jg_my_lane_kp_15": t_stats["enemy_jg_my_lane_kp_15"],
        "ally_sup_my_lane_kp_15": t_stats["ally_sup_my_lane_kp_15"],
        "enemy_sup_my_lane_kp_15": t_stats["enemy_sup_my_lane_kp_15"],
        "sup_roam_presence_15_pct": t_stats["sup_roam_presence_15_pct"],
        "sup_mid_top_presence_15_pct": t_stats[
            "sup_mid_top_presence_15_pct"
        ],
        "jg_lane_pressure_15_pct": t_stats["jg_lane_pressure_15_pct"],
        # Ранний темп и механика (Challenges)
        "had_afk_teammate": _challenge_value(
            challenges,
            "hadAfkTeammate",
            as_bool=True,
            default_if_present=False,
        ),
        "lane_minions_first_10m": _challenge_value(
            challenges,
            "laneMinionsFirst10Minutes",
            default_if_present=0,
        ),
        "jungle_cs_first_10m": _challenge_value(
            challenges,
            "jungleCsBefore10Minutes",
            default_if_present=0,
        ),
        "enemy_jg_monsters_stolen": _challenge_value(
            challenges,
            "enemyJungleMonsterKills",
            default_if_present=0,
        ),
        "scuttle_crab_kills": _challenge_value(
            challenges,
            "scuttleCrabKills",
            default_if_present=0,
        ),
        "max_cs_adv_lane_opp": _challenge_value(
            challenges,
            "maxCsAdvantageOnLaneOpponent",
            default_if_present=0,
        ),
        "max_lvl_lead_lane_opp": _challenge_value(
            challenges,
            "maxLevelLeadLaneOpponent",
            default_if_present=0,
        ),
        "early_laning_adv": _challenge_value(
            challenges,
            "earlyLaningPhaseGoldExpAdvantage",
            default_if_present=0,
        ),
        "laning_adv": _challenge_value(
            challenges,
            "laningPhaseGoldExpAdvantage",
            default_if_present=0,
        ),
        "effective_heal_and_shielding": _challenge_value(
            challenges,
            "effectiveHealAndShielding",
            default_if_present=0.0,
            digits=1,
        ),
        "save_ally_from_death": _challenge_value(
            challenges,
            "saveAllyFromDeath",
            default_if_present=0,
        ),
        "immobilize_and_kill_with_ally": _challenge_value(
            challenges,
            "immobilizeAndKillWithAlly",
            default_if_present=0,
        ),
        "control_ward_river_enemy_half_pct": _challenge_value(
            challenges,
            "controlWardTimeCoverageInRiverOrEnemyHalf",
            percent_from_fraction=True,
            default_if_present=0.0 if is_sr else None,
            digits=2,
        ),
        "vision_score_adv_lane_opp": _challenge_value(
            challenges,
            "visionScoreAdvantageLaneOpponent",
            default_if_present=0.0,
            digits=3,
        ),
        "dodge_skillshots_small_window": _challenge_value(
            challenges,
            "dodgeSkillShotsSmallWindow",
            default_if_present=0,
        ),
        "land_skillshots_early": _challenge_value(
            challenges,
            "landSkillShotsEarlyGame",
            default_if_present=0,
        ),
        "outnumbered_kills": _challenge_value(
            challenges,
            "outnumberedKills",
            default_if_present=0,
        ),
        "kills_on_laners_early_jg": _challenge_value(
            challenges,
            "killsOnLanersEarlyJungleAsJungler",
            default_if_present=0,
        ),
        "kills_on_other_lanes_early": _challenge_value(
            challenges,
            "killsOnOtherLanesEarlyJungleAsLaner",
            default_if_present=0,
        ),
        "epic_monster_steals": _challenge_value(
            challenges,
            "epicMonsterSteals",
            default_if_present=0,
        ),
        # Цена смертей, ресеты и макро
        "dead_time_seconds": dead_time_seconds,
        "dead_time_pct": dead_time_pct,
        "opp_cs_during_my_deaths": t_stats[
            "opp_cs_during_my_deaths"
        ],
        "opp_gold_during_my_deaths": t_stats[
            "opp_gold_during_my_deaths"
        ],
        "hoarding_1400g_minutes_pct": t_stats[
            "hoarding_1400g_minutes_pct"
        ],
        "recalls_estimated_count": t_stats["recalls_estimated_count"],
        "first_dragon_presence": t_stats["first_dragon_presence"],
        "first_voidgrubs_presence": t_stats["first_voidgrubs_presence"],
        "enemy_half_presence_after_15_pct": t_stats[
            "enemy_half_presence_after_15_pct"
        ],
        "avg_dist_to_nearest_ally_after_15": t_stats[
            "avg_dist_to_nearest_ally_after_15"
        ],
    }
    return order_match_row(row, BASE_EXPORT_COLUMNS)


def write_dataframe_csv_atomic(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(
        f"{path.name}.tmp.{os.getpid()}.{time.time_ns()}"
    )
    try:
        df.to_csv(tmp_path, index=False, encoding="utf-8")
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def make_backup_path(
    final_filename: Path, backup_dir: Path = BACKUP_DIR
) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return (
        backup_dir
        / f"temp_backup_{final_filename.name}_{stamp}_{os.getpid()}.csv"
    )


def remove_file_if_exists(path: Path) -> None:
    try:
        if path.exists():
            path.unlink()
    except OSError:
        pass


def save_match_export(
    rows: list[dict], filename_base: Path
) -> tuple[Path, Path, bool]:
    final_rows = calculate_tilt_metrics(rows)
    df = pd.DataFrame(final_rows)
    csv_output = filename_base.with_suffix(".csv")
    excel_output = filename_base.with_suffix(".xlsx")

    write_dataframe_csv_atomic(df, csv_output)
    excel_saved = False
    try:
        df.to_excel(excel_output, index=False)
        excel_saved = True
    except Exception as e:
        print(f"\n[!] Excel export failed: {e}")
    return csv_output, excel_output, excel_saved


def _progress_line(row: dict) -> str:
    return (
        f"{row['match_date_utc']} | {row['queue_name']} | "
        f"{row['champion']} ({row['position']}) | "
        f"Win: {row['win']} | "
        f"1st Death: {row['first_death_timestamp'] or 'Never'} | "
        f"Lvl6: {row['level_6_timestamp']} | "
        f"ItemDiff: {row['item_1_time_diff_vs_opp'] or 'N/A'}"
    )


def process_matches(
    client,
    limiter,
    match_ids,
    my_puuid: str,
    region_route: str,
    final_filename: Path,
    *,
    count: int | None = None,
    allowed_queue_ids=None,
    start_ms: int | None = None,
    end_ms: int | None = None,
    progress_mode: str = "count",
    output_dir: Path = OUTPUT_DIR,
    cache_dir: Path = CACHE_DIR,
    backup_dir: Path = BACKUP_DIR,
    get_cached_json_fn=get_cached_json,
    build_match_row_fn=build_match_row,
    save_match_export_fn=save_match_export,
) -> list[dict]:
    """Shared match download/filter/parse loop for both CLI exporters."""
    rows: list[dict] = []
    processed = 0
    skipped_by_date = 0
    backup_path = make_backup_path(final_filename, backup_dir)
    interrupted = False

    try:
        for match_id in match_ids:
            if count is not None and len(rows) >= count:
                break
            processed += 1

            match_cache = cache_dir / "matches" / f"{match_id}.json"
            match_url = (
                f"https://{region_route}.api.riotgames.com/lol/match/v5/"
                f"matches/{match_id}"
            )
            match_data = get_cached_json_fn(client, match_url, match_cache)

            if not match_data or "info" not in match_data:
                continue

            info = match_data["info"]
            qid = info.get("queueId", 0)
            match_start_ts = info.get(
                "gameStartTimestamp", info.get("gameCreation", 0)
            )

            if start_ms is not None and end_ms is not None:
                if not (start_ms <= match_start_ts <= end_ms):
                    skipped_by_date += 1
                    continue

            if allowed_queue_ids is not None and qid not in allowed_queue_ids:
                continue

            duration_sec = resolve_duration_seconds(info)
            if (
                info.get("gameEndedInEarlySurrender", False)
                or duration_sec < 300
            ):
                continue

            me = next(
                (
                    p
                    for p in info.get("participants", [])
                    if p.get("puuid") == my_puuid
                ),
                None,
            )
            if not me:
                continue

            timeline_cache = cache_dir / "timelines" / f"{match_id}.json"
            timeline_url = (
                f"https://{region_route}.api.riotgames.com/lol/match/v5/"
                f"matches/{match_id}/timeline"
            )
            timeline_data = get_cached_json_fn(
                client, timeline_url, timeline_cache
            )

            row = build_match_row_fn(
                match_id,
                match_data,
                timeline_data,
                my_puuid,
                client.item_prices,
                client.runes_map,
            )
            if not row:
                continue

            rows.append(row)
            if hasattr(limiter, "downloaded_matches"):
                limiter.downloaded_matches += 1

            detail = _progress_line(row)
            if progress_mode == "date_range":
                progress = (
                    f"{len(rows)}/{count}" if count else str(len(rows))
                )
                print(f"[{progress}] checked {processed} | {detail}")
            elif count is not None:
                print(f"[{len(rows)}/{count}] {detail}")
            else:
                print(f"[{len(rows)}] {detail}")

            if len(rows) % BACKUP_EVERY_N_MATCHES == 0:
                try:
                    write_dataframe_csv_atomic(
                        pd.DataFrame(rows), backup_path
                    )
                except Exception as e:
                    print(
                        f"[!] Could not write temporary backup "
                        f"{backup_path}: {e}"
                    )
    except KeyboardInterrupt:
        interrupted = True
        print(
            "\n[!] Interrupted by user (Ctrl+C). "
            "Saving collected matches..."
        )

    print(
        f"\n[INFO] Checked IDs: {processed}; exported matches: {len(rows)}; "
        f"skipped by local date: {skipped_by_date}."
    )

    if not rows:
        remove_file_if_exists(backup_path)
        if interrupted:
            print("\n[!] Interrupted before any match was exported.")
        else:
            print(
                "\n[!] No matches to export after queue/remake filtering. "
                "Nothing was written."
            )
        return rows

    if interrupted:
        export_base = final_filename.with_name(
            f"{final_filename.name}_partial"
        )
        print(
            "[!] Partial export will be saved with suffix '_partial'."
        )
    else:
        export_base = final_filename

    csv_output, excel_output, excel_saved = save_match_export_fn(
        rows, export_base
    )
    print(f"\n[DONE] Saved to folder '{output_dir}/':")
    print(f" -> CSV:   {csv_output}")
    if excel_saved:
        print(f" -> Excel: {excel_output}")
    else:
        print(f"[DONE] CSV saved: {csv_output}")

    remove_file_if_exists(backup_path)
    return rows
