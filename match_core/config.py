"""Shared configuration helpers for CLI exporters and the dashboard."""

from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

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
    "region": "region",
    "matches": "count",
    "matches_count": "count",
    "number": "count",
    "n": "count",
    "mode": "queue",
    "match_type": "queue",
    "filename": "output",
    "file": "output",
    "from_date": "start_date",
    "since": "start_date",
    "until_date": "end_date",
    "to_date": "end_date",
}

QUEUE_CHOICES = ["solo", "ranked", "normal", "both", "all"]
QUEUE_VALUES = set(QUEUE_CHOICES)
EXPORT_MODES = {"count", "date_range"}
SETTINGS_KEYS = (
    "api_key",
    "riot_id",
    "count",
    "queue",
    "output",
    "mode",
    "start_date",
    "end_date",
)
# main.py / main_date_range.py already use `mode` as a legacy alias for
# `queue`, so the dashboard stores its fetch mode under `fetch_mode`.
SETTING_FILE_KEYS = {key: key for key in SETTINGS_KEYS}
SETTING_FILE_KEYS["mode"] = "fetch_mode"
FILE_TO_SETTING_KEYS = {value: key for key, value in SETTING_FILE_KEYS.items()}


def load_params_file(path: Path) -> dict:
    """Read run parameters from a UTF-8 text file with key=value lines."""
    params = {}

    for line_no, raw_line in enumerate(
        Path(path).read_text(encoding="utf-8-sig").splitlines(), start=1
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
    key = str(api_key or "").strip()
    while key.upper().startswith("RGAPI-RGAPI-"):
        key = key[len("RGAPI-") :]
    return key


def get_env_api_key() -> str:
    return (os.getenv("RIOT_API_KEY") or "").strip()


def get_env_riot_id() -> str:
    return (os.getenv("DEFAULT_RIOT_ID") or "").strip()


def parse_local_date(value: str, end_of_day: bool = False) -> datetime:
    """Parse YYYY-MM-DD / DD.MM.YYYY as a local-time date."""
    value = value.strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d.%m.%y"):
        try:
            dt = datetime.strptime(value, fmt)
            break
        except ValueError:
            continue
    else:
        raise ValueError(
            f"Invalid date '{value}'. Use YYYY-MM-DD or DD.MM.YYYY."
        )

    if end_of_day:
        dt = dt.replace(hour=23, minute=59, second=59, microsecond=999000)
    return dt.astimezone()


# ---------------------------------------------------------------------------
# Dashboard settings (params.txt read / validate / write)
# ---------------------------------------------------------------------------


def read_params(params_path: Path | None = None) -> dict:
    """Read dashboard params.txt without CLI alias rewriting."""
    path = Path(params_path) if params_path is not None else Path("params.txt")
    if not path.exists():
        return {}
    params: dict[str, str] = {}
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return {}
    for line in lines:
        text = line.strip()
        if not text or text.startswith("#") or text.startswith(";"):
            continue
        if "=" not in text:
            continue
        key, value = text.split("=", 1)
        params[key.strip().lower()] = value.strip()
    return params


def current_settings(params_path: Path | None = None) -> dict:
    params = read_params(params_path)
    mode = params.get("fetch_mode", "").strip().lower()
    if mode not in EXPORT_MODES:
        legacy_mode = params.get("mode", "").strip().lower()
        mode = legacy_mode if legacy_mode in EXPORT_MODES else "count"
    return {
        "api_key": params.get("api_key", ""),
        "riot_id": params.get("riot_id", ""),
        "count": params.get("count", "20"),
        "queue": params.get("queue", "solo"),
        "output": params.get("output", ""),
        "mode": mode,
        "start_date": params.get("start_date", ""),
        "end_date": params.get("end_date", ""),
    }


def validate_settings(settings: dict) -> str | None:
    api_key = normalize_api_key(settings.get("api_key", ""))
    riot_id = str(settings.get("riot_id", "")).strip()
    queue = str(settings.get("queue", "")).strip().lower()
    mode = str(settings.get("mode") or "count").strip().lower()

    if not api_key:
        return "Укажите API key."
    if "#" not in riot_id:
        return "Riot ID должен быть в формате Name#TAG."
    if mode not in EXPORT_MODES:
        return f"Недопустимый режим подкачки: {mode}"

    if mode == "count":
        count = str(settings.get("count", "")).strip()
        if count:
            try:
                count_value = int(count)
            except ValueError:
                return "Count должен быть целым числом."
            if count_value <= 0:
                return "Count должен быть положительным."
    else:
        start_date = str(settings.get("start_date") or "").strip()
        end_date = str(settings.get("end_date") or "").strip()
        if not start_date:
            return "Укажите дату начала периода."
        try:
            datetime.strptime(start_date, "%Y-%m-%d")
        except ValueError:
            return "Дата начала должна быть в формате YYYY-MM-DD."
        if end_date:
            try:
                datetime.strptime(end_date, "%Y-%m-%d")
            except ValueError:
                return "Дата окончания должна быть в формате YYYY-MM-DD."
            if start_date > end_date:
                return "Дата начала периода позже даты окончания."

    if queue and queue not in QUEUE_VALUES:
        return f"Недопустимая очередь: {queue}"
    return None


def update_params_file(
    settings: dict,
    params_path: Path | None = None,
) -> dict:
    path = Path(params_path) if params_path is not None else Path("params.txt")
    keys = SETTINGS_KEYS
    values = {key: str(settings.get(key, "")).strip() for key in keys}
    if values.get("mode") not in EXPORT_MODES:
        values["mode"] = "count"
    values["api_key"] = normalize_api_key(values["api_key"])

    lines: list[str] = []
    if path.exists():
        try:
            lines = path.read_text(encoding="utf-8-sig").splitlines()
        except OSError:
            lines = []

    known = set(FILE_TO_SETTING_KEYS)
    seen: set[str] = set()
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if (
            "=" in stripped
            and not stripped.startswith("#")
            and not stripped.startswith(";")
        ):
            key, raw_value = stripped.split("=", 1)
            key = key.strip().lower()
            raw_value = raw_value.strip().lower()
            # Drop the old dashboard-written `mode=count/date_range` line:
            # both scripts treat `mode` as an alias for `queue`.
            if key == "mode" and raw_value in EXPORT_MODES:
                continue
            if key in known:
                setting_key = FILE_TO_SETTING_KEYS[key]
                new_lines.append(f"{key}={values[setting_key]}")
                seen.add(key)
                continue
        new_lines.append(line)

    for setting_key in keys:
        file_key = SETTING_FILE_KEYS[setting_key]
        if file_key not in seen:
            new_lines.append(f"{file_key}={values[setting_key]}")

    path.write_text("\n".join(new_lines).rstrip() + "\n", encoding="utf-8")
    return values
