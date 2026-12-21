"""Local dpm.lol-style dashboard for exported LoL match CSVs.

Run:
    python dashboard/app.py

The app reads every CSV in ../exports, normalizes the columns, deduplicates
matches by match_id and serves a local web UI.
"""

from __future__ import annotations

import argparse
import atexit
import io
import json
import math
import os
import re
import socket
import subprocess
import sys
import threading
import uuid
import warnings
import webbrowser
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import requests
from flask import Flask, jsonify, request, send_file, send_from_directory
from werkzeug.serving import make_server

warnings.filterwarnings("ignore", category=pd.errors.PerformanceWarning)

BASE_DIR = Path(__file__).resolve().parents[1]
EXPORTS_DIR = BASE_DIR / "exports"
CACHE_DIR = BASE_DIR / ".cache"
DDRAGON_DIR = CACHE_DIR / "ddragon"
PARAMS_FILE = BASE_DIR / "params.txt"
STATIC_DIR = Path(__file__).resolve().parent / "static"
ICON_PATH = STATIC_DIR / "xayah.ico"
PID_FILE = CACHE_DIR / "dashboard.pid"
LOG_FILE = BASE_DIR / "logs" / "dashboard.log"

LOCAL_TZ = datetime.now().astimezone().tzinfo

SERVER = None
TRAY_ICON = None

app = Flask(__name__, static_folder=str(STATIC_DIR), static_url_path="/static")
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0

NUMERIC_COLUMNS = [
    "game_start_timestamp",
    "queue_id",
    "duration_seconds",
    "kills",
    "deaths",
    "assists",
    "kda",
    "kill_participation_pct",
    "first_death_seconds",
    "deaths_before_objective_60s",
    "isolated_deaths",
    "solo_deaths",
    "solo_kills",
    "deaths_by_enemy_jungler_at_15",
    "gold_unspent_at_death_avg",
    "bounties_collected",
    "bounties_given",
    "team_kill_bounties_total",
    "teammates_bounties_total",
    "teammates_bounties_with_me",
    "teammates_bounties_without_me",
    "team_bounties_with_me",
    "team_bounties_without_me",
    "team_bounties_presence_pct",
    "team_kill_bounties_count",
    "teammates_bounties_with_me_count",
    "teammates_bounties_without_me_count",
    "team_objective_bounties_total",
    "team_bounties_total",
    "turret_plates_taken",
    "opp_turret_plates_taken",
    "damage_to_turrets",
    "damage_to_champions",
    "team_damage_pct",
    "damage_taken_pct",
    "damage_self_mitigated",
    "total_cc_dealt_sec",
    "time_ccing_others",
    "level_6_seconds",
    "item_1_time_diff_vs_opp_sec",
    "item0",
    "item1",
    "item2",
    "item3",
    "item4",
    "item5",
    "item6",
    "item7",
    "vision_score",
    "control_wards_bought",
    "wards_cleared",
    "wards_placed",
    "gold_earned",
    "team_gold_pct",
    "gpm",
    "cs",
    "cspm",
    "kills_at_15",
    "deaths_at_15",
    "assists_at_15",
    "opp_kills_at_15",
    "opp_deaths_at_15",
    "opp_assists_at_15",
    "opp_kills_on_me_at_15",
    "opp_kills_on_teammates_at_15",
    "gold_diff_at_15",
    "cs_diff_at_15",
    "level_diff_at_15",
    "team_kills_at_15",
    "team_deaths_at_15",
    "team_gold_diff_at_15",
    "top_gold_diff_at_15",
    "jungle_gold_diff_at_15",
    "mid_gold_diff_at_15",
    "bottom_gold_diff_at_15",
    "support_gold_diff_at_15",
    "kills_at_31",
    "deaths_at_31",
    "assists_at_31",
    "opp_kills_at_31",
    "opp_deaths_at_31",
    "opp_assists_at_31",
    "opp_kills_on_me_at_31",
    "opp_kills_on_teammates_at_31",
    "cs_at_31",
    "gold_at_31",
    "level_at_31",
    "gold_diff_at_31",
    "cs_diff_at_31",
    "level_diff_at_31",
    "team_kills_at_31",
    "team_deaths_at_31",
    "team_gold_diff_at_31",
    "top_gold_diff_at_31",
    "jungle_gold_diff_at_31",
    "mid_gold_diff_at_31",
    "bottom_gold_diff_at_31",
    "support_gold_diff_at_31",
    "dragons_team_at_31",
    "dragons_enemy_at_31",
    "barons_team_at_31",
    "barons_enemy_at_31",
    "heralds_team_at_31",
    "heralds_enemy_at_31",
    "voidgrubs_team_at_31",
    "voidgrubs_enemy_at_31",
    "towers_team_at_31",
    "towers_enemy_at_31",
    "inhibs_team_at_31",
    "inhibs_enemy_at_31",
    "minutes_since_last_game",
    "game_number_in_session",
]

BOOL_COLUMNS = [
    "win",
    "reached_31m",
    "first_blood_victim",
    "first_blood_kill",
    "first_blood_assist",
    "first_tower_kill",
    "first_tower_assist",
]

ITEM_COLUMNS = [f"item{i}" for i in range(8)]
TRINKET_IDS = {
    1104,
    3330,
    3340,
    3348,
    3349,
    3363,
    3364,
    3513,
    6702,
    772139,
    772140,
    773340,
    773348,
}

QUEUE_SHORT = {
    420: "Solo/Duo",
    440: "Flex",
    400: "Normal Draft",
    430: "Normal Blind",
    490: "Quickplay",
    450: "ARAM",
    1700: "Arena",
}

QUEUE_VALUES = {"solo", "ranked", "normal", "both", "all"}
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
SR_QUEUES = {400, 420, 430, 440, 490}
DASHBOARD_JOBS_DIR = CACHE_DIR / "dashboard_jobs"
EXPORT_JOBS: dict[str, dict] = {}
EXPORT_LOCK = threading.Lock()


# ---------------------------------------------------------------------------
# CSV loading / normalization
# ---------------------------------------------------------------------------


def read_csv_file(path: Path) -> pd.DataFrame:
    df = None
    last_error: Exception | None = None
    for encoding in ("utf-8-sig", "utf-8", "cp1251"):
        try:
            df = pd.read_csv(path, encoding=encoding, low_memory=False)
            break
        except UnicodeDecodeError as exc:
            last_error = exc
        except pd.errors.EmptyDataError:
            return pd.DataFrame()

    if df is None:
        raise last_error or ValueError(f"Could not read {path}")

    if df.empty:
        return df

    # Old exports used a misleading name for totalTimeCCDealt.
    if "enemy_cc_subtracted_time" in df.columns:
        if "total_cc_dealt_sec" in df.columns:
            df = df.drop(columns=["enemy_cc_subtracted_time"])
        else:
            df = df.rename(columns={"enemy_cc_subtracted_time": "total_cc_dealt_sec"})

    # These columns are not provided by Match-v5 and are intentionally hidden.
    df = df.drop(
        columns=[c for c in ("pick_order_turn", "is_blind_pick") if c in df.columns]
    )

    if "match_id" not in df.columns:
        return pd.DataFrame()

    df["match_id"] = df["match_id"].astype(str)

    if "game_start_timestamp" in df.columns:
        ts = pd.to_numeric(df["game_start_timestamp"], errors="coerce")
        if ts.notna().any() and ts.max() < 10**11:
            ts = ts * 1000
        df["game_start_timestamp"] = ts
    else:
        df["game_start_timestamp"] = pd.NA

    if "duration_seconds" in df.columns:
        df["duration_seconds"] = pd.to_numeric(
            df["duration_seconds"], errors="coerce"
        )

    if "win" in df.columns:
        df["win"] = (
            df["win"]
            .astype(str)
            .str.strip()
            .str.lower()
            .isin(["true", "1", "yes", "y"])
        )
    else:
        df["win"] = False

    for column in NUMERIC_COLUMNS:
        if column in df.columns:
            df[column] = pd.to_numeric(df[column], errors="coerce")

    for column in BOOL_COLUMNS:
        if column in df.columns and column != "win":
            df[column] = (
                df[column]
                .astype(str)
                .str.strip()
                .str.lower()
                .isin(["true", "1", "yes", "y"])
            )

    if "match_date_utc" in df.columns:
        dt = pd.to_datetime(df["match_date_utc"], errors="coerce", utc=True)
    else:
        dt = pd.Series(pd.NaT, index=df.index)

    missing_date = dt.isna() & df["game_start_timestamp"].notna()
    if missing_date.any():
        dt.loc[missing_date] = pd.to_datetime(
            df.loc[missing_date, "game_start_timestamp"], unit="ms", utc=True
        )

    df["match_date_utc"] = dt
    df["match_date_local"] = dt.dt.tz_convert(LOCAL_TZ)
    df["date_key"] = df["match_date_local"].dt.strftime("%Y-%m-%d")
    df["date_label"] = df["match_date_local"].dt.strftime("%b %d")
    df["match_time_local"] = df["match_date_local"].dt.strftime("%H:%M")

    if "queue_id" in df.columns:
        df["queue_id"] = (
            pd.to_numeric(df["queue_id"], errors="coerce").fillna(0).astype(int)
        )
    else:
        df["queue_id"] = 0

    for column in (
        "champion",
        "position",
        "queue_name",
        "side",
        "patch",
        "lane_opponent",
        "game_mode",
    ):
        if column not in df.columns:
            df[column] = ""
        df[column] = df[column].fillna("").astype(str)

    df["source_file"] = path.name
    df["source_mtime"] = path.stat().st_mtime
    return df


def combine_frames(frames: list[pd.DataFrame]) -> pd.DataFrame:
    frames = [f for f in frames if not f.empty]
    if not frames:
        return pd.DataFrame()

    df = pd.concat(frames, ignore_index=True, sort=False)
    df["_non_null"] = df.notna().sum(axis=1)
    df = df.sort_values(
        ["_non_null", "source_mtime"], ascending=[False, False]
    )
    df = df.drop_duplicates("match_id", keep="first").copy()
    df = df.sort_values(
        "game_start_timestamp", ascending=False, na_position="last"
    ).reset_index(drop=True)
    return df


def list_csv_files() -> list[Path]:
    if not EXPORTS_DIR.exists():
        return []
    files: list[Path] = []
    for path in EXPORTS_DIR.glob("*.csv"):
        if path.name == "temp_backup.csv" or "__merge_tmp" in path.name:
            continue
        try:
            if path.stat().st_size < 10:
                continue
        except OSError:
            continue
        files.append(path)
    return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)


class Store:
    """Cached CSV store; invalidated when files change."""

    def __init__(self) -> None:
        self._signature: tuple | None = None
        self._files: dict[str, pd.DataFrame] = {}
        self._all: pd.DataFrame | None = None
        self._main: pd.DataFrame | None = None

    def signature(self) -> tuple:
        return tuple(
            (p.name, p.stat().st_mtime_ns, p.stat().st_size)
            for p in list_csv_files()
        )

    def refresh(self) -> None:
        signature = self.signature()
        if signature != self._signature:
            self._signature = signature
            self._files = {}
            self._all = None
            self._main = None

    def file(self, name: str) -> pd.DataFrame:
        self.refresh()
        if name not in self._files:
            path = next((p for p in list_csv_files() if p.name == name), None)
            if path is None:
                raise KeyError(name)
            self._files[name] = read_csv_file(path)
        return self._files[name]

    def all(self) -> pd.DataFrame:
        self.refresh()
        if self._all is None:
            frames = [self.file(p.name) for p in list_csv_files()]
            self._all = combine_frames(frames)
        return self._all

    def main_account(self) -> pd.DataFrame:
        self.refresh()
        if self._main is None:
            account = read_params().get("riot_id")
            frames = []
            if account:
                for path in list_csv_files():
                    df = self.file(path.name)
                    if df.empty:
                        continue
                    if (
                        dataset_meta(path.name, df)["account"].lower()
                        == str(account).strip().lower()
                    ):
                        frames.append(df)
            self._main = combine_frames(frames)
        return self._main

    def get(self, dataset: str) -> pd.DataFrame:
        if dataset == "__all__":
            return self.all()
        if dataset == "__main__":
            return self.main_account()
        return self.file(dataset)


store = Store()


# ---------------------------------------------------------------------------
# Metadata
# ---------------------------------------------------------------------------


def read_params() -> dict:
    if not PARAMS_FILE.exists():
        return {}
    params: dict[str, str] = {}
    try:
        lines = PARAMS_FILE.read_text(encoding="utf-8-sig").splitlines()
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


def current_settings() -> dict:
    params = read_params()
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


def normalize_api_key(api_key: str) -> str:
    key = str(api_key or "").strip()
    while key.upper().startswith("RGAPI-RGAPI-"):
        key = key[len("RGAPI-") :]
    return key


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


def update_params_file(settings: dict) -> dict:
    keys = SETTINGS_KEYS
    values = {key: str(settings.get(key, "")).strip() for key in keys}
    if values.get("mode") not in EXPORT_MODES:
        values["mode"] = "count"
    values["api_key"] = normalize_api_key(values["api_key"])

    lines: list[str] = []
    if PARAMS_FILE.exists():
        try:
            lines = PARAMS_FILE.read_text(encoding="utf-8-sig").splitlines()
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

    PARAMS_FILE.write_text(
        "\n".join(new_lines).rstrip() + "\n", encoding="utf-8"
    )
    return values


def run_export_job(job_id: str, config_path: Path) -> None:
    job = EXPORT_JOBS[job_id]
    job["status"] = "running"
    job["started_at"] = datetime.now(timezone.utc).isoformat()

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"

    mode = job.get("mode") or "count"
    settings = job.get("options") or {}
    script_name = "main_date_range.py" if mode == "date_range" else "main.py"
    command = [
        sys.executable,
        str(BASE_DIR / script_name),
        "--config",
        str(config_path),
        "--non-interactive",
    ]
    if mode == "date_range":
        if settings.get("start_date"):
            command += ["--start-date", str(settings["start_date"])]
        if settings.get("end_date"):
            command += ["--end-date", str(settings["end_date"])]
        if settings.get("queue"):
            command += ["--queue", str(settings["queue"])]

    try:
        process = subprocess.Popen(
            command,
            cwd=str(BASE_DIR),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        job["pid"] = process.pid
        if process.stdout is not None:
            for raw in process.stdout:
                for line in raw.replace("\r", "\n").splitlines():
                    line = line.rstrip()
                    if not line:
                        continue
                    job["lines"].append(line)
                    if len(job["lines"]) > 500:
                        job["lines"] = job["lines"][-500:]
                    if mode == "date_range":
                        match = re.search(
                            r"^\[(\d+)(?:/(\d+))?\] checked (\d+)", line
                        )
                        if match:
                            job["progress"] = {
                                "current": int(match.group(1)),
                                "total": (
                                    int(match.group(2))
                                    if match.group(2)
                                    else None
                                ),
                            }
                    else:
                        match = re.search(r"\[(\d+)/(\d+)\]", line)
                        if match:
                            job["progress"] = {
                                "current": int(match.group(1)),
                                "total": int(match.group(2)),
                            }
                    if "-> CSV:" in line:
                        job["output"] = line.split("-> CSV:", 1)[1].strip()
        process.wait()
        job["returncode"] = process.returncode
        job["status"] = "done" if process.returncode == 0 else "error"
    except Exception as exc:
        job["status"] = "error"
        job["error"] = str(exc)
        job["lines"].append(f"[ERROR] {exc}")
    finally:
        job["finished_at"] = datetime.now(timezone.utc).isoformat()


def account_from_filename(name: str) -> str:
    stem = Path(name).stem
    if not stem.startswith("stats_"):
        # Custom-named exports (e.g. "emirald_to_diamond.csv") usually belong
        # to the account configured in params.txt.
        params = read_params()
        if params.get("riot_id"):
            return params["riot_id"]
        return stem
    stem = stem[6:]
    # Exports get a trailing _YYYYMMDD_HHMMSS timestamp (sometimes more than
    # once when a timestamped base name collides with an existing file).
    while re.search(r"_\d{8}_\d{6}$", stem):
        stem = re.sub(r"_\d{8}_\d{6}$", "", stem)
    # main_date_range.py names files as
    # stats_<Name>_<Tag>_<queue>_from_<YYYYMMDD> (+ timestamp above).
    # Older exports used <queue>_from_<start>_<end>_<time>.
    stem = re.sub(
        r"_(?:solo|ranked|normal|both|all)_from_\d{8}"
        r"(?:_\d{8})?(?:_\d{6})?$",
        "",
        stem,
    )
    # Legacy date-range exports without a queue token.
    stem = re.sub(r"_from_\d{8}(?:_\d{8})?(?:_\d{6})?$", "", stem)
    stem = re.sub(r"_\d{8}$", "", stem)
    if "_" in stem:
        base, tag = stem.rsplit("_", 1)
        if re.fullmatch(r"[A-Za-z0-9]{1,8}", tag):
            return f"{base}#{tag}"
    return stem


def region_from_match_id(match_id: str) -> str:
    match = re.match(r"^([A-Z]+)", str(match_id))
    return match.group(1) if match else "—"


def dataset_meta(dataset: str, df: pd.DataFrame) -> dict:
    params = read_params()
    if dataset == "__all__":
        account = params.get("riot_id") or "All accounts"
        label = "All CSV (deduped)"
    elif dataset == "__main__":
        account = params.get("riot_id") or "Main account"
        label = "Main account (all CSVs)"
    else:
        account = account_from_filename(dataset)
        label = dataset

    rows = len(df)
    wins = int(df["win"].sum()) if rows and "win" in df.columns else 0
    start = df["match_date_local"].min() if rows else None
    end = df["match_date_local"].max() if rows else None
    mtime = df["source_mtime"].max() if rows and "source_mtime" in df.columns else None

    return {
        "id": dataset,
        "label": label,
        "account": account,
        "rows": rows,
        "wins": wins,
        "losses": rows - wins,
        "winrate": round(wins / rows * 100, 1) if rows else 0,
        "start": start.strftime("%d.%m.%Y") if pd.notna(start) else None,
        "end": end.strftime("%d.%m.%Y") if pd.notna(end) else None,
        "mtime": (
            datetime.fromtimestamp(mtime, tz=timezone.utc).isoformat()
            if mtime is not None and pd.notna(mtime)
            else None
        ),
        "region": (
            region_from_match_id(df["match_id"].iloc[0]) if rows else None
        ),
    }


# ---------------------------------------------------------------------------
# DataDragon metadata
# ---------------------------------------------------------------------------

_ddragon_version_cache: str | None = None


def ddragon_version() -> str:
    global _ddragon_version_cache
    if _ddragon_version_cache:
        return _ddragon_version_cache

    versions_path = DDRAGON_DIR / "versions.json"
    if versions_path.exists():
        try:
            versions = json.loads(versions_path.read_text(encoding="utf-8"))
            if versions:
                _ddragon_version_cache = versions[0]
                return _ddragon_version_cache
        except Exception:
            pass

    if DDRAGON_DIR.exists():
        dirs = [
            p
            for p in DDRAGON_DIR.iterdir()
            if p.is_dir() and re.match(r"^\d+\.\d+\.\d+$", p.name)
        ]
        if dirs:
            dirs.sort(
                key=lambda p: tuple(int(x) for x in p.name.split(".")),
                reverse=True,
            )
            _ddragon_version_cache = dirs[0].name
            return _ddragon_version_cache

    _ddragon_version_cache = "14.21.1"
    return _ddragon_version_cache


def load_ddragon_json(filename: str, url: str) -> dict | list | None:
    version = ddragon_version()
    path = DDRAGON_DIR / version / filename
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass

    try:
        response = requests.get(url, timeout=20)
        response.raise_for_status()
        data = response.json()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding="utf-8")
        return data
    except Exception:
        return None


def build_meta(df: pd.DataFrame) -> dict:
    version = ddragon_version()
    base = f"https://ddragon.leagueoflegends.com/cdn/{version}"

    item_json = (
        load_ddragon_json(
            "item.json", f"{base}/data/en_US/item.json"
        )
        or {}
    )
    champion_json = (
        load_ddragon_json(
            "champion.json", f"{base}/data/en_US/champion.json"
        )
        or {}
    )
    spell_json = (
        load_ddragon_json(
            "summoner.json", f"{base}/data/en_US/summoner.json"
        )
        or {}
    )
    rune_json = (
        load_ddragon_json(
            "runesReforged.json", f"{base}/data/en_US/runesReforged.json"
        )
        or []
    )

    item_data = item_json.get("data", {}) if isinstance(item_json, dict) else {}
    champion_data = (
        champion_json.get("data", {}) if isinstance(champion_json, dict) else {}
    )
    spell_data = spell_json.get("data", {}) if isinstance(spell_json, dict) else {}

    champion_by_name = {
        value.get("name"): value.get("id")
        for value in champion_data.values()
        if value.get("name") and value.get("id")
    }

    used_items: set[int] = set()
    for column in ITEM_COLUMNS:
        if column in df.columns:
            values = pd.to_numeric(df[column], errors="coerce").dropna()
            used_items.update(int(v) for v in values if int(v) > 0)

    items = {}
    for item_id in sorted(used_items):
        details = item_data.get(str(item_id))
        if details:
            items[str(item_id)] = {
                "name": details.get("name", str(item_id)),
                "icon": f"{base}/img/item/{item_id}.png",
            }

    champion_names = set()
    for column in ("champion", "lane_opponent"):
        if column in df.columns:
            champion_names.update(
                str(v) for v in df[column].dropna().unique() if str(v)
            )
    for column in ("my_team", "enemy_team"):
        if column in df.columns:
            for value in df[column].dropna().unique():
                for name in str(value).split(","):
                    name = name.strip()
                    if name:
                        champion_names.add(name)

    champions = {}
    for name in sorted(champion_names):
        key = champion_by_name.get(name) or re.sub(r"[^A-Za-z0-9]", "", name)
        champions[name] = {
            "key": key,
            "icon": f"{base}/img/champion/{key}.png",
        }

    spell_images = {
        value.get("name"): value.get("image", {}).get("full")
        for value in spell_data.values()
        if value.get("name")
    }
    used_spells = set()
    for column in ("summoner_spell_1", "summoner_spell_2"):
        if column in df.columns:
            used_spells.update(str(v) for v in df[column].dropna().unique() if str(v))
    spells = {
        name: {"icon": f"{base}/img/spell/{spell_images[name]}"}
        for name in used_spells
        if spell_images.get(name)
    }

    rune_icons = {}
    if isinstance(rune_json, list):
        for tree in rune_json:
            for slot in tree.get("slots", []):
                for rune in slot.get("runes", []):
                    if rune.get("name") and rune.get("icon"):
                        rune_icons[rune["name"]] = rune["icon"]
    used_runes = set()
    if "primary_rune" in df.columns:
        used_runes.update(
            str(v) for v in df["primary_rune"].dropna().unique() if str(v)
        )
    runes = {
        name: {"icon": f"https://ddragon.leagueoflegends.com/cdn/img/{rune_icons[name]}"}
        for name in used_runes
        if rune_icons.get(name)
    }

    return {
        "version": version,
        "items": items,
        "champions": champions,
        "spells": spells,
        "runes": runes,
    }


# ---------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------


def _num(val, default=0.0):
    if val is None or (isinstance(val, str) and val == ""):
        return default
    try:
        f = float(val)
        return default if math.isnan(f) else f
    except (TypeError, ValueError):
        return default


def _has_num(val) -> bool:
    """True when val is present and can be interpreted as a non-NaN number."""
    if val is None:
        return False
    if isinstance(val, str) and not val.strip():
        return False
    try:
        return not math.isnan(float(val))
    except (TypeError, ValueError):
        return False


def _bool(val) -> bool:
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() == "true"


def _clip(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def _norm(val: float, target: float, scale: float) -> float:
    """Гладкая S-кривая. При val == target возвращает 56.0."""
    return 56.0 + 44.0 * math.tanh((val - target) / scale)


# Ролевые эталоны (откалиброваны под Emerald-Diamond+ с запасом под Master)
ROLE_CONFIG = {
    "BOTTOM": {
        "weights": {"L": 0.22, "E": 0.24, "C": 0.24, "D": 0.18, "O": 0.12},
        "cspm": 7.2, "cspm_scale": 1.6,
        "gpm": 445.0, "gpm_scale": 100.0,
        "dpm_base": 660.0, "dpm_scale": 300.0,
        "kp": 45.0, "kp_scale": 18.0,
        "cc_per_m": 0.75, "cc_scale": 0.9,
        "d30_norm": 4.4,
        "turret_dpm": 240.0, "turret_scale": 220.0,
        "vis_per_m": 0.95, "vis_scale": 0.45,
        "pink_cap": 4.0,
        "dgr_target": 1.00,
        "solo_death_pen": 6.0, "iso_free": 1,
    },
    "MID": {
        "weights": {"L": 0.22, "E": 0.20, "C": 0.28, "D": 0.16, "O": 0.14},
        "cspm": 7.1, "cspm_scale": 1.6,
        "gpm": 420.0, "gpm_scale": 95.0,
        "dpm_base": 690.0, "dpm_scale": 320.0,
        "kp": 49.0, "kp_scale": 18.0,
        "cc_per_m": 1.05, "cc_scale": 1.0,
        "d30_norm": 4.6,
        "turret_dpm": 190.0, "turret_scale": 170.0,
        "vis_per_m": 1.05, "vis_scale": 0.45,
        "pink_cap": 4.0,
        "dgr_target": 1.02,
        "solo_death_pen": 3.5, "iso_free": 2,
    },
    "TOP": {
        "weights": {"L": 0.24, "E": 0.18, "C": 0.22, "D": 0.16, "O": 0.20},
        "cspm": 6.8, "cspm_scale": 1.6,
        "gpm": 405.0, "gpm_scale": 95.0,
        "dpm_base": 620.0, "dpm_scale": 290.0,
        "kp": 38.0, "kp_scale": 18.0,
        "cc_per_m": 0.90, "cc_scale": 0.9,
        "d30_norm": 4.8,
        "turret_dpm": 240.0, "turret_scale": 210.0,
        "vis_per_m": 0.90, "vis_scale": 0.45,
        "pink_cap": 4.0,
        "dgr_target": 0.95,
        "solo_death_pen": 3.5, "iso_free": 3,
    },
    "JUNGLE": {
        "weights": {"L": 0.18, "E": 0.15, "C": 0.29, "D": 0.16, "O": 0.22},
        "cspm": 5.6, "cspm_scale": 1.4,
        "gpm": 390.0, "gpm_scale": 90.0,
        "dpm_base": 490.0, "dpm_scale": 250.0,
        "kp": 55.0, "kp_scale": 17.0,
        "cc_per_m": 1.15, "cc_scale": 0.95,
        "d30_norm": 4.8,
        "turret_dpm": 110.0, "turret_scale": 130.0,
        "vis_per_m": 1.25, "vis_scale": 0.50,
        "pink_cap": 6.0,
        "dgr_target": 0.90,
        "solo_death_pen": 4.0, "iso_free": 3,
    },
    "SUPPORT": {
        "weights": {"L": 0.18, "E": 0.05, "C": 0.30, "D": 0.17, "O": 0.30},
        "cspm": 1.1, "cspm_scale": 0.6,
        "gpm": 280.0, "gpm_scale": 65.0,
        "dpm_base": 290.0, "dpm_scale": 200.0,
        "kp": 58.0, "kp_scale": 16.0,
        "cc_per_m": 1.75, "cc_scale": 1.1,
        "d30_norm": 5.5,
        "turret_dpm": 65.0, "turret_scale": 80.0,
        "vis_per_m": 2.2, "vis_scale": 0.85,
        "pink_cap": 10.0,
        "dgr_target": 0.70,
        "solo_death_pen": 5.5, "iso_free": 1,
    },
}


def calculate_match_cpi(row: dict) -> dict:
    dur_s = _num(row.get("duration_seconds"), 0.0)
    if dur_s < 600:  # Игнорируем ремейки/ранние ливы < 10 мин
        return {"score": None, "reason": "remake_or_too_short"}

    try:
        qid = int(row.get("queue_id") or 0)
    except (TypeError, ValueError):
        qid = 0
    if qid and qid not in SR_QUEUES:
        return {"score": None, "reason": "not_summoners_rift"}

    dur_m = dur_s / 60.0
    pos = str(row.get("position", "BOTTOM")).upper()
    if pos not in ROLE_CONFIG:
        pos = "BOTTOM"
    cfg = ROLE_CONFIG[pos]

    # Базовые метрики
    kills = _num(row.get("kills"), 0.0)
    deaths = _num(row.get("deaths"), 0.0)
    assists = _num(row.get("assists"), 0.0)
    kp = _num(row.get("kill_participation_pct"), 0.0)

    cspm = _num(row.get("cspm"), 0.0)
    gpm = _num(row.get("gpm"), 0.0)
    team_dmg_pct = _num(row.get("team_damage_pct"), 0.0)
    team_gold_pct = max(1.0, _num(row.get("team_gold_pct"), 20.0))
    dmg_champs = _num(row.get("damage_to_champions"), 0.0)
    dmg_turrets = _num(row.get("damage_to_turrets"), 0.0)
    dmg_taken_pct = _num(row.get("damage_taken_pct"), 0.0)
    dmg_mitigated = _num(row.get("damage_self_mitigated"), 0.0)
    cc_others = _num(row.get("time_ccing_others"), 0.0)

    # ==========================================================
    # 1. LANING & EARLY TEMPO (L_score)
    # ==========================================================
    gd15 = _num(row.get("gold_diff_at_15"), 0.0)
    csd15 = _num(row.get("cs_diff_at_15"), 0.0)
    lvld15 = _num(row.get("level_diff_at_15"), 0.0)
    supp_gd15 = _num(row.get("support_gold_diff_at_15"), 0.0)
    jg_gd15 = _num(row.get("jungle_gold_diff_at_15"), 0.0)
    bot_gd15 = _num(row.get("bottom_gold_diff_at_15"), 0.0)
    team_gd15 = _num(row.get("team_gold_diff_at_15"), 0.0)
    allies_gd15 = team_gd15 - gd15
    deaths15 = _num(row.get("deaths_at_15"), 0.0)
    jg_deaths15 = _num(row.get("deaths_by_enemy_jungler_at_15"), 0.0)
    plates_taken = _num(row.get("turret_plates_taken"), 0.0)
    plates_opp = _num(row.get("opp_turret_plates_taken"), 0.0)
    plates_available = _has_num(row.get("turret_plates_taken")) and _has_num(
        row.get("opp_turret_plates_taken")
    )

    # Двусторонняя контекстная поправка @15: учитываем и просевшего,
    # и сильно выигравшего союзника (чтобы не завышать лёгкую линию).
    if pos == "BOTTOM":
        adj_gd15 = (
            gd15
            - 0.35 * min(0.0, supp_gd15)
            - 0.15 * min(0.0, jg_gd15)
            - 0.12 * max(0.0, supp_gd15 - 400.0)
            - 0.08 * max(0.0, jg_gd15 - 600.0)
        )
    elif pos == "SUPPORT":
        adj_gd15 = (
            gd15
            - 0.25 * min(0.0, bot_gd15)
            - 0.10 * max(0.0, bot_gd15 - 500.0)
        )
    else:
        adj_gd15 = (
            gd15
            - 0.15 * min(0.0, jg_gd15)
            - 0.08 * max(0.0, jg_gd15 - 600.0)
        )

    l_gd = _norm(adj_gd15, 0.0, 1200.0)
    l_csd = _norm(csd15, 0.0, 22.0) if pos != "SUPPORT" else _norm(lvld15, 0.0, 1.2)
    l_lvl = _norm(lvld15, 0.0, 1.2)

    item1_diff = _num(row.get("item_1_time_diff_vs_opp_sec"), None)
    if item1_diff is not None:
        l_item = _norm(-item1_diff, 0.0, 140.0)
        L_raw = 0.40 * l_gd + 0.22 * l_csd + 0.15 * l_lvl + 0.23 * l_item
    else:
        L_raw = 0.48 * l_gd + 0.30 * l_csd + 0.22 * l_lvl

    if plates_available:
        plates_adj = 3.0 * math.tanh((plates_taken - plates_opp) / 2.5)
        L_raw += plates_adj

    # Ранние ошибки до 15-й минуты
    first_death_s = _num(row.get("first_death_seconds"), None)
    early_pen = max(0.0, deaths15 - 1.5) * 4.5
    if first_death_s is not None and first_death_s < 210:
        if jg_deaths15 >= 2 and jg_gd15 < -800:
            early_pen += 3.0
        else:
            early_pen += 5.5
    if _bool(row.get("first_blood_victim")):
        early_pen += 2.5
    opp_roam_kills15 = _num(row.get("opp_kills_on_teammates_at_15"), 0.0)
    if (
        _has_num(row.get("opp_kills_on_teammates_at_15"))
        and opp_roam_kills15 >= 2.0
        and gd15 < 400.0
        and csd15 < 10.0
        and _has_num(row.get("turret_plates_taken"))
        and plates_taken == 0.0
    ):
        early_pen += 2.5

    L_score = _clip(L_raw - early_pen)

    # ==========================================================
    # 2. ECONOMIC EFFICIENCY & SCALING (E_score)
    # ==========================================================
    dgr = team_dmg_pct / team_gold_pct
    e_cs = _norm(cspm, cfg["cspm"], cfg["cspm_scale"])
    e_gpm = _norm(gpm, cfg["gpm"], cfg["gpm_scale"])
    e_dgr = _norm(dgr, cfg["dgr_target"], 0.36)

    # Наказание за жадный небэк с полным карманом
    gold_unspent = _num(row.get("gold_unspent_at_death_avg"), 0.0)
    if deaths == 0:
        e_reset = 92.0
    else:
        raw_reset = _norm(-gold_unspent, -720.0, 340.0)
        death_weight = min(1.0, deaths / 3.0)
        e_reset = 70.0 * (1.0 - death_weight) + raw_reset * death_weight

    if pos == "SUPPORT":
        E_raw = 0.45 * e_gpm + 0.30 * e_dgr + 0.25 * e_reset
    else:
        E_raw = 0.30 * e_cs + 0.22 * e_gpm + 0.33 * e_dgr + 0.15 * e_reset

    # Защита от "АФК-пассажира": только при явном АФК-уроне
    if (
        pos in ("BOTTOM", "MID")
        and dgr < 0.70
        and team_dmg_pct < 14.5
        and dur_m >= 18.0
    ):
        cap = 55.0 - max(0.0, (0.70 - dgr) * 45.0)
        E_raw = min(E_raw, max(20.0, cap))

    E_score = _clip(E_raw)

    # ==========================================================
    # 3. COMBAT IMPACT & UTILITY (C_score)
    # ==========================================================
    dpm = dmg_champs / dur_m
    # В коротких играх порог DPM ниже, в 35–40м лейтах выше
    adj_dpm_target = cfg["dpm_base"] * (
        0.72 + 0.38 * min(dur_m, 40.0) / 40.0
    )
    c_dpm = _norm(dpm, adj_dpm_target, cfg["dpm_scale"])

    # Защита от набивателей урона через постоянный фид
    deaths_per_10m = deaths / (dur_m / 10.0)
    if deaths_per_10m > 2.8:
        c_dpm -= min(14.0, (deaths_per_10m - 2.8) * 6.0)

    c_kp = _norm(kp, cfg["kp"], cfg["kp_scale"])
    c_cc = _norm(cc_others / dur_m, cfg["cc_per_m"], cfg["cc_scale"])

    eff_kda = (kills + 0.7 * assists) / max(0.7, deaths)
    c_kda = _norm(eff_kda, 2.8, 2.5)

    # Вклад танкованием/фронтом (особенно важно для TOP/JG/SUP)
    front_metric = dmg_taken_pct + (
        dmg_mitigated / max(1.0, dur_m * 10.0)
    ) * 0.20
    c_front = _norm(front_metric, 20.0, 9.0)

    if pos in ("BOTTOM", "MID"):
        C_raw = 0.42 * c_dpm + 0.28 * c_kp + 0.24 * c_kda + 0.06 * c_cc
    elif pos == "TOP":
        C_raw = (
            0.30 * c_dpm
            + 0.20 * c_kp
            + 0.18 * c_kda
            + 0.14 * c_cc
            + 0.18 * c_front
        )
    elif pos == "JUNGLE":
        C_raw = (
            0.24 * c_dpm
            + 0.28 * c_kp
            + 0.20 * c_kda
            + 0.14 * c_cc
            + 0.14 * c_front
        )
    else:  # SUPPORT
        C_raw = (
            0.12 * c_dpm
            + 0.32 * c_kp
            + 0.20 * c_kda
            + 0.24 * c_cc
            + 0.12 * c_front
        )

    # Bounty / Clutch Impact: личные стрики + присутствие в командных файтах
    bounties_collected = (
        _num(row.get("bounties_collected"), 0.0)
        if _has_num(row.get("bounties_collected"))
        else 0.0
    )
    personal_bounty_bonus = 3.0 * math.tanh(bounties_collected / 600.0)

    team_kill_bounties_total = _num(
        row.get("team_kill_bounties_total"), 0.0
    )
    presence_pct = row.get("team_bounties_presence_pct")
    if team_kill_bounties_total > 0.0 and _has_num(presence_pct):
        presence_adj = 3.0 * math.tanh(
            (_num(presence_pct, 60.0) - 60.0) / 30.0
        )
    else:
        presence_adj = 0.0

    bounty_adj = personal_bounty_bonus + presence_adj
    C_score = _clip(C_raw + bounty_adj)

    # ==========================================================
    # 4. DISCIPLINE & ANTI-THROW (D_score)
    # ==========================================================
    d_per_30 = deaths / max(0.35, dur_m / 30.0)
    d_base = _norm(-d_per_30, -cfg["d30_norm"], 3.4)

    deaths_obj = _num(row.get("deaths_before_objective_60s"), 0.0)
    solo_d = _num(row.get("solo_deaths"), 0.0)
    iso_d = _num(row.get("isolated_deaths"), 0.0)
    bounties_given = _num(row.get("bounties_given"), 0.0)

    throw_pen = (
        deaths_obj * 5.0
        + solo_d * (cfg["solo_death_pen"] * 0.75)
        + max(0.0, iso_d - cfg["iso_free"]) * 2.5
        + min(9.0, bounties_given / 150.0)
    )

    zero_death_bonus = 6.0 if (deaths == 0 and dur_m >= 15.0) else 0.0
    raw_d = d_base + zero_death_bonus - throw_pen
    if raw_d < 20.0:
        D_score = max(8.0, 20.0 - (20.0 - raw_d) * 0.45)
    else:
        D_score = _clip(raw_d)

    # ==========================================================
    # 5. OBJECTIVES, TOWERS & VISION (O_score)
    # ==========================================================
    plates_diff_per_30 = (plates_taken - plates_opp) / max(0.4, dur_m / 30.0)

    o_turret_dmg = _norm(
        dmg_turrets / dur_m, cfg["turret_dpm"], cfg["turret_scale"]
    )
    o_plates = _norm(plates_diff_per_30, 0.0, 9.0)
    first_tower_bonus = (
        7.0
        if _bool(row.get("first_tower_kill"))
        else (3.5 if _bool(row.get("first_tower_assist")) else 0.0)
    )

    vis_per_m = _num(row.get("vision_score"), 0.0) / dur_m
    wards_cleared_m = _num(row.get("wards_cleared"), 0.0) / dur_m
    pinks = min(_num(row.get("control_wards_bought"), 0.0), cfg["pink_cap"])

    o_vis = (
        0.60 * _norm(vis_per_m, cfg["vis_per_m"], cfg["vis_scale"])
        + 0.25 * _norm(wards_cleared_m, 0.22, 0.22)
        + 0.15
        * _norm(
            pinks,
            cfg["pink_cap"] * 0.55,
            cfg["pink_cap"] * 0.45,
        )
    )

    if pos == "SUPPORT":
        O_raw = (
            0.15 * o_turret_dmg
            + 0.15 * o_plates
            + 0.70 * o_vis
            + first_tower_bonus * 0.5
        )
    else:
        O_raw = 0.45 * o_turret_dmg + 0.25 * o_plates + 0.30 * o_vis + first_tower_bonus

    # Если игра дошла до 31+ минуты — учитываем контроль нейтралов и строений
    if _bool(row.get("reached_31m")):
        dr_diff = _num(row.get("dragons_team_at_31"), 0.0) - _num(
            row.get("dragons_enemy_at_31"), 0.0
        )
        br_diff = _num(row.get("barons_team_at_31"), 0.0) - _num(
            row.get("barons_enemy_at_31"), 0.0
        )
        tw_diff = _num(row.get("towers_team_at_31"), 0.0) - _num(
            row.get("towers_enemy_at_31"), 0.0
        )
        grubs_diff = _num(row.get("voidgrubs_team_at_31"), 0.0) - _num(
            row.get("voidgrubs_enemy_at_31"), 0.0
        )
        inhib_diff = _num(row.get("inhibs_team_at_31"), 0.0) - _num(
            row.get("inhibs_enemy_at_31"), 0.0
        )
        diff = (
            dr_diff
            + 1.5 * br_diff
            + 0.35 * tw_diff
            + 0.20 * grubs_diff
            + 1.2 * inhib_diff
        )
        macro_adj = 4.5 * math.tanh(diff / 4.5)
        O_raw += macro_adj

    team_objective_bounties = _num(
        row.get("team_objective_bounties_total"), 0.0
    )
    if team_objective_bounties > 0.0 and allies_gd15 < -500.0:
        O_raw += 2.5 * math.tanh(team_objective_bounties / 1000.0)

    O_score = _clip(O_raw)

    # ==========================================================
    # ИТОГОВАЯ СБОРКА (ВЕСА + ЗАКОН СЛАБОГО ЗВЕНА + КОНТЕКСТ КОМАНДЫ)
    # ==========================================================
    w = cfg["weights"]
    base_cpi = (
        w["L"] * L_score
        + w["E"] * E_score
        + w["C"] * C_score
        + w["D"] * D_score
        + w["O"] * O_score
    )

    # Штраф за провал одного из ключевых столпов ("Закон слабого звена")
    min_pillar = min(L_score, E_score, C_score, D_score, O_score)
    weak_link_pen = (
        (30.0 - min_pillar) * 0.14 if min_pillar < 30.0 else 0.0
    )

    # Контекст силы 4 союзников к 15-й минуте
    team_ctx = 0.0
    if allies_gd15 < -1000 and D_score >= 45.0:
        team_ctx = 5.0 * math.tanh((-allies_gd15 - 1000.0) / 4000.0)
    elif allies_gd15 > 1500 and base_cpi < 58.0:
        team_ctx = -3.5 * math.tanh((allies_gd15 - 1500.0) / 4500.0)

    final_score = max(
        10.0, _clip(base_cpi - weak_link_pen + team_ctx)
    )

    return {
        "score": round(final_score, 1),
        "pillars": {
            "L_laning": round(L_score, 1),
            "E_economy": round(E_score, 1),
            "C_combat": round(C_score, 1),
            "D_discipline": round(D_score, 1),
            "O_objectives": round(O_score, 1),
        },
        "modifiers": {
            "dgr": round(dgr, 2),
            "weak_link_pen": round(weak_link_pen, 1),
            "team_context_adj": round(team_ctx, 1),
            "bounty_adj": round(bounty_adj, 1),
        },
    }


def queue_short(row: dict) -> str:
    try:
        qid = int(row.get("queue_id") or 0)
    except (TypeError, ValueError):
        qid = 0
    return QUEUE_SHORT.get(qid) or str(row.get("queue_name") or "Other")


def attach_cpi_columns(df: pd.DataFrame) -> pd.DataFrame:
    work = df.copy()
    cpi_results = work.apply(calculate_match_cpi, axis=1)
    work["score"] = [result.get("score") for result in cpi_results]
    work["cpi_reason"] = [result.get("reason") for result in cpi_results]

    pillar_map = {
        "L_laning": "cpi_laning",
        "E_economy": "cpi_economy",
        "C_combat": "cpi_combat",
        "D_discipline": "cpi_discipline",
        "O_objectives": "cpi_objectives",
    }
    for src, dest in pillar_map.items():
        work[dest] = [
            (result.get("pillars") or {}).get(src) for result in cpi_results
        ]

    modifier_map = {
        "dgr": "cpi_dgr",
        "weak_link_pen": "cpi_weak_link_pen",
        "team_context_adj": "cpi_team_context",
        "bounty_adj": "cpi_bounty_adj",
    }
    for src, dest in modifier_map.items():
        work[dest] = [
            (result.get("modifiers") or {}).get(src) for result in cpi_results
        ]
    return work


def _fmt_optional(value, digits: int = 1) -> str:
    if value is None or pd.isna(value):
        return "—"
    try:
        return f"{float(value):.{digits}f}"
    except (TypeError, ValueError):
        return "—"


def build_cpi_explanation(rows: list[dict]) -> str:
    lines = [
        "CPI (Composite Performance Index) — оценка 0..100.",
        "56 = эталон Emerald-Diamond+, выше — лучше.",
        "Формула: L×wL + E×wE + C×wC + D×wD + O×wO − weak-link penalty + team context.",
        "L — Laning, E — Economy, C — Combat, D — Discipline, O — Objectives.",
        "Веса: Bot 0.22/0.24/0.24/0.18/0.12 · Mid 0.22/0.20/0.28/0.16/0.14 · "
        "Top 0.24/0.18/0.22/0.16/0.20 · Jungle 0.18/0.15/0.29/0.16/0.22 · "
        "Support 0.18/0.05/0.30/0.17/0.30.",
        "L: двусторонняя контекстная поправка gold diff @15 на союзников "
        "(Bot/Support/остальные), модификатор пластин 3·tanh(Δplates/2.5), "
        "штраф +2.5 за роумы оппонента без ответа на линии.",
        "E: штраф за небэк масштабируется числом смертей "
        "(1 смерть — мягко, 3+ — работает в полную силу).",
        "C: у Bot/Mid веса DPM 0.42 / KP 0.28 / KDA 0.24 / CC 0.06; "
        "клатч-баунти: личные стрики (до +3) и присутствие в командных "
        "баунти-файтах (60% = 0, до ±3).",
        "O: макро-поправка по драконам/баронам/башням/войдграбам/ингибаторам "
        "и камбэк-бонус за объективные баунти при просадке союзников.",
        "team context: бонус при просадке союзников; штраф за сильных союзников — "
        "только при base CPI < 58.",
        "",
        f"Матчи ({len(rows)}):",
    ]
    for row in rows:
        match_id = row.get("match_id")
        score = row.get("score")
        if score is None or pd.isna(score):
            reason = row.get("cpi_reason") or "нет данных"
            lines.append(f"{match_id} — CPI — ({reason})")
            continue

        weak = row.get("cpi_weak_link_pen")
        if weak is None or pd.isna(weak) or float(weak) <= 0:
            weak_text = "0"
        else:
            weak_text = f"-{_fmt_optional(weak)}"

        team = row.get("cpi_team_context")
        team_text = _fmt_optional(team)
        if team is not None and not pd.isna(team) and float(team) > 0:
            team_text = f"+{team_text}"

        bounty = row.get("cpi_bounty_adj")
        bounty_text = _fmt_optional(bounty)
        if bounty is not None and not pd.isna(bounty) and float(bounty) > 0:
            bounty_text = f"+{bounty_text}"

        lines.append(
            f"{match_id} — CPI {_fmt_optional(score)} | "
            f"L {_fmt_optional(row.get('cpi_laning'))} · "
            f"E {_fmt_optional(row.get('cpi_economy'))} · "
            f"C {_fmt_optional(row.get('cpi_combat'))} · "
            f"D {_fmt_optional(row.get('cpi_discipline'))} · "
            f"O {_fmt_optional(row.get('cpi_objectives'))} | "
            f"weak-link {weak_text} · team {team_text} · "
            f"bounty {bounty_text} · "
            f"DGR {_fmt_optional(row.get('cpi_dgr'), 2)}"
        )
    return "\n".join(lines)


def split_item_slots(values: list[int]) -> tuple[list[int], int]:
    """Return (inventory_items, trinket_id).

    Old Match-v5 schema: item0..item5 = inventory, item6 = trinket.
    New schema with a 7th slot: item0..item6 = inventory, item7 = trinket.
    If item6 is not a known trinket and item7 is empty, treat item0..item6
    as seven inventory slots.
    """
    vals = [int(v or 0) for v in values]
    while len(vals) < 8:
        vals.append(0)
    if vals[7] > 0:
        return vals[:7], vals[7]
    if vals[6] in TRINKET_IDS:
        return vals[:6], vals[6]
    return vals[:7], 0


def dataframe_to_records(df: pd.DataFrame) -> list[dict]:
    if df.empty:
        return []

    work = df.copy()
    work["result"] = (
        work["win"].fillna(False).astype(bool).map({True: "Win", False: "Loss"})
    )
    work["queue_short"] = work.apply(queue_short, axis=1)
    work = attach_cpi_columns(work)
    work["date_key"] = work["date_key"].fillna("Unknown")
    work["date_label"] = work["date_label"].fillna("Unknown")
    work["match_time_local"] = work["match_time_local"].fillna("")

    for column in ITEM_COLUMNS:
        if column not in work.columns:
            work[column] = 0
        work[column] = (
            pd.to_numeric(work[column], errors="coerce").fillna(0).astype(int)
        )

    item_values = work[[f"item{i}" for i in range(8)]].fillna(0).astype(int).values.tolist()
    split_items = [split_item_slots(values) for values in item_values]
    work["items"] = [items for items, _ in split_items]
    work["trinket"] = [trinket for _, trinket in split_items]

    drop = [
        column
        for column in ("source_file", "source_mtime", "_non_null")
        if column in work.columns
    ]
    work = work.drop(columns=drop)

    return json.loads(
        work.to_json(orient="records", date_format="iso", force_ascii=False)
    )


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.after_request
def no_cache_api(response):
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.get("/")
def index():
    return send_from_directory(STATIC_DIR, "index.html")


@app.get("/api/datasets")
def api_datasets():
    files = list_csv_files()
    if not files:
        return jsonify({"datasets": [], "default": None})

    datasets = []
    for path in files:
        try:
            df = store.file(path.name)
        except Exception:
            continue
        if df.empty:
            continue
        datasets.append(dataset_meta(path.name, df))

    all_df = store.all()
    if not all_df.empty:
        datasets.insert(0, dataset_meta("__all__", all_df))

    main_df = store.main_account()
    if not main_df.empty:
        datasets.insert(1, dataset_meta("__main__", main_df))

    if not datasets:
        return jsonify({"datasets": [], "default": None})

    candidates = [d for d in datasets if d["id"] != "__all__"]
    default = max(candidates or datasets, key=lambda d: d["rows"])["id"]

    special = [d for d in datasets if d["id"] in ("__all__", "__main__")]
    rest = sorted(
        [d for d in datasets if d["id"] not in ("__all__", "__main__")],
        key=lambda d: (-d["rows"], d["label"]),
    )
    datasets = special + rest
    return jsonify({"datasets": datasets, "default": default})


@app.get("/api/data")
def api_data():
    dataset = request.args.get("dataset") or "__all__"
    try:
        df = store.get(dataset)
    except KeyError:
        return jsonify({"error": "Dataset not found"}), 404

    if df.empty:
        return jsonify({"error": "Dataset is empty"}), 404

    records = dataframe_to_records(df)
    columns = list(records[0].keys()) if records else []
    return jsonify(
        {
            "dataset": dataset,
            "dataset_meta": dataset_meta(dataset, df),
            "params_account": read_params().get("riot_id"),
            "matches": records,
            "meta": build_meta(df),
            "columns": columns,
        }
    )


@app.post("/api/export")
def api_export():
    payload = request.get_json(silent=True) or {}
    dataset = payload.get("dataset") or "__all__"
    ids = payload.get("ids")
    fmt = str(payload.get("format") or "csv").lower()
    start_date = str(payload.get("start_date") or "").strip()
    end_date = str(payload.get("end_date") or "").strip()

    for label, value in (("начала", start_date), ("окончания", end_date)):
        if not value:
            continue
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError:
            return (
                jsonify(
                    {"error": f"Дата {label} должна быть в формате YYYY-MM-DD."}
                ),
                400,
            )
    if start_date and end_date and start_date > end_date:
        return jsonify({"error": "Дата начала периода позже даты окончания."}), 400

    try:
        df = store.get(dataset)
    except KeyError:
        return jsonify({"error": "Dataset not found"}), 404

    if df.empty:
        return jsonify({"error": "Dataset is empty"}), 400

    if ids is not None:
        if not isinstance(ids, list) or not ids:
            return jsonify({"error": "No matches selected"}), 400
        df = df[df["match_id"].isin([str(item) for item in ids])]
        if df.empty:
            return jsonify({"error": "Selected matches not found"}), 404

    if start_date or end_date:
        if "date_key" not in df.columns:
            return jsonify({"error": "В датасете нет дат матчей"}), 400
        if start_date:
            df = df[df["date_key"].fillna("") >= start_date]
        if end_date:
            df = df[df["date_key"].fillna("") <= end_date]
        if df.empty:
            return jsonify({"error": "Нет матчей за выбранный период"}), 404

    df = df.sort_values(
        "game_start_timestamp", ascending=False, na_position="last"
    )
    drop = [
        column
        for column in ("source_file", "source_mtime", "_non_null")
        if column in df.columns
    ]
    df = df.drop(columns=drop)
    df = attach_cpi_columns(df)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    if fmt == "xlsx":
        excel_df = df.copy()
        for column in excel_df.columns:
            if isinstance(excel_df[column].dtype, pd.DatetimeTZDtype):
                excel_df[column] = excel_df[column].dt.tz_localize(None)
        buffer = io.BytesIO()
        excel_df.to_excel(buffer, index=False)
        buffer.seek(0)
        return send_file(
            buffer,
            mimetype=(
                "application/vnd.openxmlformats-officedocument."
                "spreadsheetml.sheet"
            ),
            as_attachment=True,
            download_name=f"lol_matches_{stamp}.xlsx",
        )

    csv_bytes = df.to_csv(index=False).encode("utf-8-sig")
    return send_file(
        io.BytesIO(csv_bytes),
        mimetype="text/csv; charset=utf-8",
        as_attachment=True,
        download_name=f"lol_matches_{stamp}.csv",
    )


@app.get("/api/settings")
def api_settings():
    return jsonify(
        {
            "settings": current_settings(),
            "params_file": str(PARAMS_FILE),
        }
    )


@app.post("/api/settings")
def api_save_settings():
    payload = request.get_json(silent=True) or {}
    settings = {
        key: str(payload.get(key, "")).strip() for key in SETTINGS_KEYS
    }
    error = validate_settings(settings)
    if error:
        return jsonify({"error": error}), 400
    saved = update_params_file(settings)
    return jsonify({"ok": True, "settings": saved})


@app.post("/api/export/run")
def api_export_run():
    payload = request.get_json(silent=True) or {}
    settings = {
        key: str(payload.get(key, "")).strip() for key in SETTINGS_KEYS
    }
    error = validate_settings(settings)
    if error:
        return jsonify({"error": error}), 400
    mode = str(settings.get("mode") or "count").strip().lower()
    settings["mode"] = mode

    save = bool(payload.get("save", True))

    with EXPORT_LOCK:
        if any(
            job["status"] in ("queued", "running")
            for job in EXPORT_JOBS.values()
        ):
            return (
                jsonify(
                    {
                        "error": "Экспорт уже выполняется. "
                        "Дождитесь завершения."
                    }
                ),
                409,
            )

        job_id = uuid.uuid4().hex[:12]
        if save:
            settings = update_params_file(settings)
            config_path = PARAMS_FILE
        else:
            DASHBOARD_JOBS_DIR.mkdir(parents=True, exist_ok=True)
            config_path = DASHBOARD_JOBS_DIR / f"{job_id}.txt"
            config_path.write_text(
                "\n".join(
                    f"{SETTING_FILE_KEYS.get(key, key)}={value}"
                    for key, value in settings.items()
                ),
                encoding="utf-8",
            )

        EXPORT_JOBS[job_id] = {
            "id": job_id,
            "status": "queued",
            "mode": mode,
            "options": {
                "start_date": str(settings.get("start_date", "")),
                "end_date": str(settings.get("end_date", "")),
                "queue": str(settings.get("queue", "")),
            },
            "lines": [],
            "progress": None,
            "output": None,
            "returncode": None,
            "started_at": None,
            "finished_at": None,
            "save": save,
        }
        threading.Thread(
            target=run_export_job,
            args=(job_id, config_path),
            daemon=True,
        ).start()

    return jsonify(
        {
            "job_id": job_id,
            "saved": save,
            "config": str(config_path),
        }
    )


@app.get("/api/export/status/<job_id>")
def api_export_status(job_id: str):
    job = EXPORT_JOBS.get(job_id)
    if job is None:
        return jsonify({"error": "Job not found"}), 404
    return jsonify(job)


@app.post("/api/cpi-export")
def api_cpi_export():
    payload = request.get_json(silent=True) or {}
    dataset = payload.get("dataset") or "__all__"
    ids = payload.get("ids")
    start_date = str(payload.get("start_date") or "").strip()
    end_date = str(payload.get("end_date") or "").strip()
    fmt = str(payload.get("format") or "csv_ext").lower()

    try:
        df = store.get(dataset)
    except KeyError:
        return jsonify({"error": "Dataset not found"}), 404

    if df.empty:
        return jsonify({"error": "Dataset is empty"}), 400

    if ids:
        if not isinstance(ids, list):
            return jsonify({"error": "ids must be a list"}), 400
        df = df[df["match_id"].isin([str(item) for item in ids])]
    elif start_date or end_date:
        if start_date:
            df = df[df["date_key"].fillna("") >= start_date]
        if end_date:
            df = df[df["date_key"].fillna("") <= end_date]

    if df.empty:
        return jsonify({"error": "Нет матчей под выбранные условия"}), 404

    df = df.sort_values(
        "game_start_timestamp", ascending=False, na_position="last"
    )
    df = attach_cpi_columns(df)
    rows = df.to_dict("records")

    def cell(value, digits: int = 1) -> str:
        if value is None or pd.isna(value):
            return ""
        try:
            return f"{float(value):.{digits}f}"
        except (TypeError, ValueError):
            return ""

    if fmt == "csv_ext":
        lines = ["match_id,cpi,L,E,C,D,O,weak_link_pen,team_ctx"]
        for row in rows:
            lines.append(
                ",".join(
                    [
                        str(row.get("match_id")),
                        cell(row.get("score")),
                        cell(row.get("cpi_laning")),
                        cell(row.get("cpi_economy")),
                        cell(row.get("cpi_combat")),
                        cell(row.get("cpi_discipline")),
                        cell(row.get("cpi_objectives")),
                        cell(row.get("cpi_weak_link_pen")),
                        cell(row.get("cpi_team_context")),
                    ]
                )
            )
        content = "\n".join(lines) + "\n"
        extension = "csv"
    elif fmt == "csv":
        lines = ["match_id,cpi"]
        for row in rows:
            lines.append(f"{row.get('match_id')},{cell(row.get('score'))}")
        content = "\n".join(lines) + "\n"
        extension = "csv"
    else:
        lines = []
        for row in rows:
            score = row.get("score")
            score_text = (
                "—" if score is None or pd.isna(score) else f"{float(score):.1f}"
            )
            lines.append(f"{row.get('match_id')} -- {score_text}")
        content = "\n".join(lines) + "\n"
        extension = "txt"

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return jsonify(
        {
            "filename": f"lol_cpi_{stamp}.{extension}",
            "content": content,
            "explanation": build_cpi_explanation(rows),
            "count": len(rows),
            "format": fmt,
        }
    )


@app.post("/api/shutdown")
def api_shutdown():
    threading.Timer(0.5, shutdown_server).start()
    return jsonify({"ok": True})


@app.get("/favicon.ico")
def favicon():
    if ICON_PATH.exists():
        return send_file(ICON_PATH, mimetype="image/x-icon")
    return ("", 204)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def find_free_port(start: int, attempts: int = 30) -> int:
    for port in range(start, start + attempts):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            try:
                sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return start


def setup_logging(hidden: bool = False) -> None:
    if not (hidden or sys.stdout is None or sys.stderr is None):
        return
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    stream = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
    sys.stdout = stream
    sys.stderr = stream


def read_pid_file() -> dict | None:
    try:
        if PID_FILE.exists():
            return json.loads(PID_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None
    return None


def pid_running(pid: int) -> bool:
    if not pid:
        return False
    try:
        result = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        for line in result.stdout.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[1] == str(pid):
                return True
    except Exception:
        return False
    return False


def write_pid_file(port: int, url: str) -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    PID_FILE.write_text(
        json.dumps({"pid": os.getpid(), "port": port, "url": url}),
        encoding="utf-8",
    )


def remove_pid_file() -> None:
    try:
        if PID_FILE.exists():
            PID_FILE.unlink()
    except Exception:
        pass


def shutdown_server() -> None:
    global SERVER, TRAY_ICON
    server = SERVER
    SERVER = None
    if server is not None:
        try:
            server.shutdown()
        except Exception:
            pass

    icon = TRAY_ICON
    TRAY_ICON = None
    if icon is not None:
        try:
            icon.stop()
        except Exception:
            pass

    remove_pid_file()


def run_tray(url: str) -> bool:
    global TRAY_ICON
    try:
        import pystray
        from PIL import Image, ImageDraw
    except Exception as exc:
        print(f"[!] Tray icon unavailable: {exc}")
        return False

    try:
        image = Image.open(ICON_PATH)
    except Exception:
        image = Image.new("RGBA", (64, 64), (10, 10, 18, 255))
        draw = ImageDraw.Draw(image)
        draw.ellipse((12, 12, 52, 52), fill=(160, 107, 255, 255))

    def open_dashboard(icon, item):
        webbrowser.open(url)

    def stop_server(icon, item):
        shutdown_server()

    def open_log(icon, item):
        if LOG_FILE.exists():
            os.startfile(str(LOG_FILE))

    def exit_app(icon, item):
        shutdown_server()
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("Open dashboard", open_dashboard, default=True),
        pystray.MenuItem("Stop server", stop_server),
        pystray.MenuItem("Open log", open_log),
        pystray.MenuItem("Exit", exit_app),
    )
    TRAY_ICON = pystray.Icon(
        "lol_dashboard",
        image,
        "LoL Match Dashboard",
        menu,
    )
    TRAY_ICON.run()
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="LoL Match Dashboard")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument(
        "--tray",
        action="store_true",
        help="Run with a tray icon (suitable for pythonw).",
    )
    parser.add_argument(
        "--hidden",
        action="store_true",
        help="Redirect output to logs/dashboard.log.",
    )
    args = parser.parse_args()

    setup_logging(hidden=args.hidden or args.tray)

    existing = read_pid_file()
    if existing and pid_running(int(existing.get("pid", 0) or 0)):
        url = existing.get("url") or f"http://127.0.0.1:{args.port}"
        print(f"[INFO] Dashboard already running: {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return

    port = find_free_port(args.port)
    url = f"http://127.0.0.1:{port}"

    global SERVER
    SERVER = make_server("127.0.0.1", port, app, threaded=True)
    write_pid_file(port, url)
    atexit.register(remove_pid_file)

    print("=" * 60)
    print("  LoL Match Dashboard")
    print(f"  {url}")
    print("  CSV folder:", EXPORTS_DIR)
    print("  Stop: tray icon / Stop button / stop_dashboard.bat")
    print("=" * 60)

    if not args.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()

    if args.tray:
        server_thread = threading.Thread(
            target=SERVER.serve_forever, daemon=True
        )
        server_thread.start()
        try:
            if not run_tray(url):
                print(
                    "[!] Tray unavailable; server continues in background."
                )
                server_thread.join()
        finally:
            shutdown_server()
    else:
        try:
            SERVER.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            shutdown_server()


if __name__ == "__main__":
    main()
