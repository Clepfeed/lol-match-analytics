"""Collect all matches in a local-date range (thin wrapper over match_core)."""

from __future__ import annotations

import argparse
from datetime import datetime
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
    parse_local_date,
)
from match_core.exporter import (
    BACKUP_DIR,
    BACKUP_EVERY_N_MATCHES,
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

DEFAULT_QUEUE = "ranked"
FALLBACK_QUEUE_MODES = {"solo", "ranked", "normal"}


def build_argument_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "League of Legends Match Exporter — all ranked matches "
            "in a local-date range"
        )
    )
    parser.add_argument("--api-key", help="Riot API Key", default=None)
    parser.add_argument(
        "--riot-id", help="Riot ID (Format: Name#TAG)", default=None
    )
    parser.add_argument(
        "-n",
        "--count",
        type=int,
        help="Optional safety limit (default: all matches in range)",
        default=None,
    )
    parser.add_argument(
        "--start-date",
        help=(
            "Start date inclusive, local time. "
            "Formats: YYYY-MM-DD or DD.MM.YYYY"
        ),
        default=None,
    )
    parser.add_argument(
        "--end-date",
        help=(
            "End date inclusive, local time. "
            "Formats: YYYY-MM-DD or DD.MM.YYYY. Default: today."
        ),
        default=None,
    )
    parser.add_argument(
        "-q",
        "--queue",
        choices=QUEUE_CHOICES,
        help="Match type (default: params.txt queue, otherwise ranked)",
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


def load_config_params(args) -> tuple[Path | None, dict]:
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
        if file_params.get("count"):
            print(
                "[INFO] 'count' is ignored in this build; "
                "all matches in the date range are exported."
            )
    return config_path, file_params


def resolve_queue_mode(args, file_params: dict, config_path: Path | None) -> str:
    queue_raw = args.queue or file_params.get("queue") or DEFAULT_QUEUE
    queue_mode = str(queue_raw).strip().lower()
    if queue_mode not in QUEUE_CHOICES:
        source = (
            "CLI"
            if args.queue
            else (str(config_path) if file_params.get("queue") else "default")
        )
        sys.exit(
            f"\n[ERROR] Invalid queue '{queue_mode}' in {source}. "
            f"Allowed values: {', '.join(QUEUE_CHOICES)}."
        )
    return queue_mode


def resolve_region_override(args, file_params: dict) -> str | None:
    region_raw = args.region or file_params.get("region") or ""
    region = str(region_raw).strip().lower()
    if region and region not in MATCH_REGIONS:
        sys.exit(
            f"\n[ERROR] Unsupported region '{region}'. "
            f"Allowed values: {', '.join(MATCH_REGIONS)}."
        )
    return region or None


def resolve_date_range(args, file_params: dict) -> tuple[datetime, datetime]:
    start_raw = args.start_date or file_params.get("start_date")
    end_raw = args.end_date or file_params.get("end_date")

    if not start_raw:
        if args.non_interactive:
            sys.exit(
                "\n[ERROR] Start date is missing. Pass --start-date "
                "or set start_date in the parameters file."
            )
        start_raw = input(
            "Start date inclusive (YYYY-MM-DD or DD.MM.YYYY): "
        ).strip()

    try:
        start_dt = parse_local_date(start_raw, end_of_day=False)
        if end_raw:
            end_dt = parse_local_date(end_raw, end_of_day=True)
        else:
            end_dt = datetime.now().astimezone().replace(
                hour=23, minute=59, second=59, microsecond=999000
            )
    except ValueError as e:
        sys.exit(f"\n[ERROR] {e}")

    if start_dt > end_dt:
        sys.exit("\n[ERROR] Start date is later than end date.")
    return start_dt, end_dt


def main(argv: list[str] | None = None):
    parser = build_argument_parser()
    args = parser.parse_args(argv)

    config_path, file_params = load_config_params(args)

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

    game_name, tag_line = [
        part.strip() for part in riot_id.split("#", 1)
    ]

    queue_mode = resolve_queue_mode(args, file_params, config_path)
    region_override = resolve_region_override(args, file_params)
    start_dt, end_dt = resolve_date_range(args, file_params)

    count = args.count
    if count is not None and count <= 0:
        sys.exit("\n[ERROR] Optional count limit must be positive.")

    output_name = (
        args.output or file_params.get("output") or ""
    ).strip()
    if output_name:
        base_filename = output_name
        force_timestamp = False
    else:
        base_filename = (
            f"stats_{game_name}_{tag_line}_{queue_mode}_"
            f"from_{start_dt.strftime('%Y%m%d')}"
        )
        force_timestamp = True
    final_filename = resolve_output_filename(
        base_filename,
        output_dir=OUTPUT_DIR,
        force_timestamp=force_timestamp,
    )

    limiter = RiotRateLimiter(target_count=count or 0)
    client = RiotApiClient(api_key, limiter)

    print(f"\n[1/3] Resolving Account {game_name}#{tag_line}...")
    try:
        my_puuid, region_route = resolve_account_identity(
            game_name,
            tag_line,
            client,
            region_override=region_override,
        )
    except ValueError as e:
        sys.exit(f"\n[ERROR] {e}")

    type_param = ""
    if queue_mode in ("solo", "ranked"):
        type_param = "&type=ranked"
    elif queue_mode == "normal":
        type_param = "&type=normal"
    allowed_queue_ids = QUEUE_MODE_IDS.get(queue_mode)

    start_sec = int(start_dt.timestamp())
    end_sec = int(end_dt.timestamp())
    start_ms = int(start_dt.timestamp() * 1000)
    end_ms = int(end_dt.timestamp() * 1000)
    time_param = f"&startTime={start_sec}&endTime={end_sec}"

    print(
        f"[2/3] Fetching {queue_mode} match IDs: "
        f"{start_dt.strftime('%d.%m.%Y %H:%M')} - "
        f"{end_dt.strftime('%d.%m.%Y %H:%M')} local time "
        f"(region: {region_route.upper()})..."
    )
    match_ids = iter_match_ids_with_fallback(
        client,
        region_route,
        my_puuid,
        type_param,
        time_param,
        allow_unfiltered_fallback=args.allow_unfiltered_fallback,
    )

    limit_text = f", safety limit: {count}" if count else ""
    print(
        f"[3/3] Processing all matches in range{limit_text} "
        "(fetching Match + Timeline)..."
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
        start_ms=start_ms,
        end_ms=end_ms,
        progress_mode="date_range",
        output_dir=OUTPUT_DIR,
        cache_dir=CACHE_DIR,
        backup_dir=BACKUP_DIR,
        get_cached_json_fn=get_cached_json,
        build_match_row_fn=build_match_row,
        save_match_export_fn=save_match_export,
    )


if __name__ == "__main__":
    main()
