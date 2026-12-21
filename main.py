"""Collect the latest matches by count (thin CLI wrapper over match_core)."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys

from match_core.config import (
    KNOWN_PARAMS,
    PARAM_ALIASES,
    QUEUE_CHOICES,
    discover_params_file,
    load_params_file,
    normalize_api_key,
)
from match_core.exporter import (
    BACKUP_DIR,
    OUTPUT_DIR,
    build_match_row,
    calculate_tilt_metrics,
    format_duration,
    process_matches,
    resolve_duration_seconds,
    resolve_output_filename,
    save_match_export,
)
from match_core.riot_api import (
    CACHE_DIR,
    MATCH_REGIONS,
    RiotApiClient,
    RiotRateLimiter,
    detect_match_region,
    get_cached_json,
    get_puuid_global,
    iter_match_ids,
    iter_match_ids_with_fallback,
    resolve_account_identity,
)
from match_core.timeline import (
    QUEUE_MODE_IDS,
    QUEUE_NAMES,
    ROLE_MAP,
    SPELL_MAP,
    SR_ALL_QUEUES,
    SR_NORMAL_QUEUES,
    SR_RANKED_QUEUES,
    parse_timeline_extended,
)


def build_argument_parser() -> argparse.ArgumentParser:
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
    parser.add_argument(
        "--allow-unfiltered-fallback",
        action="store_true",
        help=(
            "If the server queue filter returns no matches, retry without it. "
            "Disabled by default to avoid downloading unrelated queues."
        ),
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
    return parser


def _load_config(args):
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
    return config_path, file_params


def main(argv: list[str] | None = None):
    parser = build_argument_parser()
    args = parser.parse_args(argv)
    config_path, file_params = _load_config(args)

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
    if count is None:
        if args.non_interactive:
            count = 20
        else:
            raw_count = input(
                "Number of matches to fetch (default: 20): "
            ).strip()
            count = int(raw_count) if raw_count.isdigit() else 20
    if count <= 0:
        sys.exit("\n[ERROR] Count must be a positive integer.")

    output_name = (args.output or file_params.get("output") or "").strip()
    if output_name:
        base_filename = output_name
        force_timestamp = False
    else:
        base_filename = f"stats_{game_name}_{tag_line}"
        force_timestamp = True
    final_filename = resolve_output_filename(
        base_filename,
        output_dir=OUTPUT_DIR,
        force_timestamp=force_timestamp,
    )

    region_raw = args.region or file_params.get("region") or ""
    region_override = str(region_raw).strip().lower() or None
    if region_override and region_override not in MATCH_REGIONS:
        sys.exit(
            f"\n[ERROR] Unsupported region '{region_override}'. "
            f"Allowed values: {', '.join(MATCH_REGIONS)}."
        )

    limiter = RiotRateLimiter(target_count=count)
    client = RiotApiClient(api_key, limiter)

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
        f"[2/3] Fetching match IDs (region: {region_route.upper()}, "
        f"filter: {queue_mode.upper()})..."
    )
    match_ids = iter_match_ids_with_fallback(
        client,
        region_route,
        my_puuid,
        type_param,
        allow_unfiltered_fallback=args.allow_unfiltered_fallback,
    )

    print(
        f"[3/3] Processing matches (fetching Match + Timeline, target: {count})..."
    )
    process_matches(
        client,
        limiter,
        match_ids,
        my_puuid,
        region_route,
        final_filename,
        count=count,
        allowed_queue_ids=allowed_queue_ids,
        progress_mode="count",
        output_dir=OUTPUT_DIR,
        cache_dir=CACHE_DIR,
        backup_dir=BACKUP_DIR,
        get_cached_json_fn=get_cached_json,
        build_match_row_fn=build_match_row,
        save_match_export_fn=save_match_export,
    )


if __name__ == "__main__":
    main()
