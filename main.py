import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
import time
from urllib.parse import quote
import pandas as pd
import requests

from main_date_range import (
    RiotApiClient,
    RiotRateLimiter,
    build_match_row,
    calculate_tilt_metrics,
    detect_match_region,
    format_duration,
    get_cached_json,
    get_puuid_global,
    iter_match_ids,
    iter_match_ids_with_fallback,
    parse_timeline_extended,
    resolve_account_identity,
    resolve_duration_seconds,
    resolve_output_filename,
    save_match_export,
)

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

OUTPUT_DIR = Path("exports")
CACHE_DIR = Path(".cache")
DDRAGON_CACHE_DIR = CACHE_DIR / "ddragon"

MATCH_REGIONS = ["europe", "americas", "asia", "sea"]
# account-v1 has no 'sea' cluster (SEA accounts live on 'asia').
ACCOUNT_REGIONS = ["europe", "americas", "asia"]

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

MAX_MATCH_IDS_BATCH = 100

# Parameters that can be supplied from a plain-text file (key=value).
DEFAULT_PARAM_FILES = ("params.txt", "riot_params.txt")
KNOWN_PARAMS = {
    "api_key",
    "riot_id",
    "count",
    "queue",
    "region",
    "output",
    "fetch_mode",
    "start_date",
    "end_date",
}
PARAM_ALIASES = {
    "apikey": "api_key",
    "riot_api_key": "api_key",
    "key": "api_key",
    "summoner": "riot_id",
    "summoner_name": "riot_id",
    "riot": "riot_id",
    "cluster": "region",
    "match_region": "region",
    "matches": "count",
    "matches_count": "count",
    "number": "count",
    "n": "count",
    "mode": "queue",
    "match_type": "queue",
    "filename": "output",
    "file": "output",
}


# API client, caching, timeline parsing and row building are shared with
# main_date_range.py so count-mode and date-range exports stay in lockstep.


def load_params_file(path: Path) -> dict:
    """Read run parameters from a UTF-8 text file with key=value lines."""
    params = {}

    for line_no, raw_line in enumerate(
        path.read_text(encoding="utf-8-sig").splitlines(), start=1
    ):
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue

        if "=" in line:
            key, value = line.split("=", 1)
        elif ":" in line:
            key, value = line.split(":", 1)
        else:
            raise ValueError(
                f"{path}:{line_no}: expected 'key=value', got {line!r}"
            )

        key = key.strip().lower().replace("-", "_")
        key = PARAM_ALIASES.get(key, key)
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]

        if not key:
            raise ValueError(f"{path}:{line_no}: empty parameter name")
        params[key] = value

    return params


def discover_params_file() -> Path | None:
    """Look for params.txt / riot_params.txt in the working directory."""
    for name in DEFAULT_PARAM_FILES:
        candidate = Path(name)
        if candidate.is_file():
            return candidate
    return None


def normalize_api_key(api_key: str) -> str:
    """Collapse an accidentally duplicated 'RGAPI-' prefix."""
    key = api_key.strip()
    while key.upper().startswith("RGAPI-RGAPI-"):
        key = key[len("RGAPI-") :]
    return key


# Timeline parsing, row building and session metrics live in main_date_range.py so
# both exporters (count mode and date-range mode) always produce the same
# columns and metric semantics.

def main():
    parser = argparse.ArgumentParser(
        description="League of Legends Advanced Match Exporter"
    )
    parser.add_argument("--api-key", help="Riot API Key", default=None)
    parser.add_argument(
        "--riot-id", help="Riot ID (Format: Name#TAG)", default=None
    )
    parser.add_argument(
        "-n", "--count", type=int, help="Matches count", default=None
    )
    parser.add_argument(
        "-q",
        "--queue",
        choices=QUEUE_CHOICES,
        help="Match type",
        default=None,
    )
    parser.add_argument(
        "--region",
        choices=MATCH_REGIONS,
        help=(
            "Riot match region cluster (also supported in params.txt as "
            "'region'). Skips region auto-detection when given."
        ),
        default=None,
    )
    parser.add_argument("-o", "--output", help="Output filename", default=None)
    parser.add_argument(
        "-c",
        "--config",
        "--params",
        dest="config",
        help=(
            "TXT file with parameters (key=value). "
            "params.txt is loaded automatically if present."
        ),
        default=None,
    )
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="Never prompt; fail if required parameters are missing.",
    )

    args = parser.parse_args()

    config_path = Path(args.config) if args.config else discover_params_file()
    file_params = {}
    if config_path:
        if not config_path.is_file():
            sys.exit(f"\n[ERROR] Parameters file not found: {config_path}")
        try:
            file_params = load_params_file(config_path)
        except (OSError, ValueError) as e:
            sys.exit(f"\n[ERROR] Could not load parameters file: {e}")

        print(f"[CONFIG] Loaded parameters from: {config_path}")
        unknown = sorted(set(file_params) - KNOWN_PARAMS)
        if unknown:
            print(f"[!] Ignoring unknown parameters: {', '.join(unknown)}")

    # Precedence: CLI arguments > parameters file > environment > prompt.
    api_key = (
        args.api_key
        or file_params.get("api_key")
        or os.getenv("RIOT_API_KEY")
        or ""
    ).strip()
    if not api_key:
        if args.non_interactive:
            sys.exit(
                "\n[ERROR] API key is missing. Set api_key in params.txt, "
                "RIOT_API_KEY, or pass --api-key."
            )
        api_key = input("Enter Riot API Key: ").strip()

    normalized_key = normalize_api_key(api_key)
    if normalized_key != api_key:
        print(
            "[!] Warning: duplicated 'RGAPI-' prefix in API key; "
            "fixed automatically."
        )
        api_key = normalized_key

    riot_id = (
        args.riot_id
        or file_params.get("riot_id")
        or os.getenv("DEFAULT_RIOT_ID")
        or ""
    ).strip()
    if not riot_id:
        if args.non_interactive:
            sys.exit(
                "\n[ERROR] Riot ID is missing. Set riot_id in params.txt, "
                "DEFAULT_RIOT_ID, or pass --riot-id."
            )
        riot_id = input("Enter Riot ID (Format: Name#TAG): ").strip()

    if "#" not in riot_id:
        sys.exit("Invalid Riot ID format! Must include tag: Name#TAG")

    game_name, tag_line = [part.strip() for part in riot_id.split("#", 1)]

    queue_mode = args.queue or file_params.get("queue")
    if queue_mode:
        queue_mode = queue_mode.strip().lower()
        if queue_mode not in QUEUE_CHOICES:
            sys.exit(
                f"\n[ERROR] Invalid queue '{queue_mode}' in {config_path}. "
                f"Allowed values: {', '.join(QUEUE_CHOICES)}"
            )
    if not queue_mode:
        if args.non_interactive:
            queue_mode = "solo"
        else:
            print("\nSelect match types:")
            print("  [1] Ranked Solo/Duo only (queueId 420) [DEFAULT]")
            print("  [2] Ranked only (Solo/Duo + Flex)")
            print("  [3] Normals only (Draft + Quickplay)")
            print("  [4] Ranked & Normals (Summoner's Rift)")
            print("  [5] All matches")
            q_choice = input("Choice [Press Enter for '1']: ").strip() or "1"
            mapping = {
                "1": "solo",
                "2": "ranked",
                "3": "normal",
                "4": "both",
                "5": "all",
            }
            queue_mode = mapping.get(q_choice, "solo")

    count = args.count
    if count is None and file_params.get("count"):
        raw_count = file_params["count"].strip()
        try:
            count = int(raw_count)
        except ValueError:
            sys.exit(
                f"\n[ERROR] Invalid count '{raw_count}' in {config_path}. "
                "Expected a positive integer."
            )
        if count <= 0:
            sys.exit("\n[ERROR] Count must be a positive integer.")
    if count is None:
        if args.non_interactive:
            count = 20
        else:
            raw_count = input(
                "Number of matches to fetch (default: 20): "
            ).strip()
            count = int(raw_count) if raw_count.isdigit() else 20

    output_name = (args.output or file_params.get("output") or "").strip()
    if output_name:
        base_filename = output_name
        force_timestamp = False
    else:
        # Default: account name + local timestamp, e.g.
        # stats_Player_TAG_20261130_143946.csv (for Player#TAG)
        base_filename = f"stats_{game_name}_{tag_line}"
        force_timestamp = True
    final_filename = resolve_output_filename(
        base_filename, force_timestamp=force_timestamp
    )

    limiter = RiotRateLimiter(target_count=count)
    client = RiotApiClient(api_key, limiter)

    region_raw = args.region or file_params.get("region") or ""
    region_override = str(region_raw).strip().lower() or None
    if region_override and region_override not in MATCH_REGIONS:
        sys.exit(
            f"\n[ERROR] Unsupported region '{region_override}'. "
            f"Allowed values: {', '.join(MATCH_REGIONS)}."
        )

    print(f"\n[1/3] Resolving Account {game_name}#{tag_line}...")
    try:
        my_puuid, region_route = resolve_account_identity(
            game_name, tag_line, client, region_override=region_override
        )
    except ValueError as e:
        sys.exit(f"\n[ERROR] {e}")

    type_param = ""
    if queue_mode in ("solo", "ranked"):
        type_param = "&type=ranked"
    elif queue_mode == "normal":
        type_param = "&type=normal"

    allowed_queue_ids = QUEUE_MODE_IDS.get(queue_mode)

    print(
        f"[2/3] Fetching match IDs (region: {region_route.upper()}, filter: {queue_mode.upper()})..."
    )
    match_ids = iter_match_ids_with_fallback(
        client,
        region_route,
        my_puuid,
        type_param,
        allow_unfiltered_fallback=True,
    )

    print(
        f"[3/3] Processing matches (fetching Match + Timeline, target: {count})..."
    )
    rows = []

    for match_id in match_ids:
        if len(rows) >= count:
            break

        match_cache = CACHE_DIR / "matches" / f"{match_id}.json"
        match_url = f"https://{region_route}.api.riotgames.com/lol/match/v5/matches/{match_id}"
        match_data = get_cached_json(client, match_url, match_cache)

        if not match_data or "info" not in match_data:
            continue

        info = match_data["info"]
        qid = info.get("queueId", 0)

        if allowed_queue_ids is not None and qid not in allowed_queue_ids:
            continue

        duration_sec = resolve_duration_seconds(info)

        if info.get("gameEndedInEarlySurrender", False) or duration_sec < 300:
            continue

        participants = info["participants"]
        me = next((p for p in participants if p["puuid"] == my_puuid), None)
        if not me:
            continue

        timeline_cache = CACHE_DIR / "timelines" / f"{match_id}.json"
        timeline_url = f"https://{region_route}.api.riotgames.com/lol/match/v5/matches/{match_id}/timeline"
        timeline_data = get_cached_json(client, timeline_url, timeline_cache)

        row = build_match_row(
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
        limiter.downloaded_matches += 1

        print(
            f"[{len(rows)}/{count}] {row['match_date_utc']} | "
            f"{row['queue_name']} | {row['champion']} ({row['position']}) | "
            f"Win: {row['win']} | "
            f"1st Death: {row['first_death_timestamp'] or 'Never'} | "
            f"Lvl6: {row['level_6_timestamp']} | "
            f"ItemDiff: {row['item_1_time_diff_vs_opp'] or 'N/A'}"
        )

        if len(rows) % 5 == 0:
            pd.DataFrame(rows).to_csv(
                OUTPUT_DIR / "temp_backup.csv", index=False
            )

    if not rows:
        print(
            "\n[!] No matches to export after queue/remake filtering. "
            "Nothing was written."
        )
        return

    csv_output, excel_output, excel_saved = save_match_export(
        rows, final_filename
    )
    print(f"\n[DONE] Saved to folder '{OUTPUT_DIR}/':")
    print(f" -> CSV:   {csv_output}")
    if excel_saved:
        print(f" -> Excel: {excel_output}")
    else:
        print(f"[DONE] CSV saved: {csv_output}")

    temp_backup = OUTPUT_DIR / "temp_backup.csv"
    if temp_backup.exists():
        temp_backup.unlink()


if __name__ == "__main__":
    main()