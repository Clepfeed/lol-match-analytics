"""Local dpm.lol-style dashboard for exported LoL match CSVs.

Run:
    python dashboard/app.py
    python -m dashboard.app

The app reads every CSV in ../exports, normalizes the columns, deduplicates
matches by match_id and serves a local web UI.
"""

from __future__ import annotations

import argparse
import atexit
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import threading
import uuid
import warnings
import webbrowser
from datetime import datetime, timezone

# Make imports work for all launch styles:
#   python dashboard/app.py
#   python -m dashboard.app
#   dashboard/run_dashboard_hidden.bat
BASE_DIR = Path(__file__).resolve().parents[1]
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import pandas as pd
import requests
from flask import Flask, jsonify, request, send_file, send_from_directory
from werkzeug.serving import make_server

from match_core.config import (
    EXPORT_MODES,
    FILE_TO_SETTING_KEYS,
    QUEUE_VALUES,
    SETTING_FILE_KEYS,
    SETTINGS_KEYS,
    current_settings as _core_current_settings,
    normalize_api_key,
    read_params as _core_read_params,
    update_params_file as _core_update_params_file,
    validate_settings as _core_validate_settings,
)
from match_core.schema import (
    BOOL_COLUMNS,
    COLUMN_RENAMES,
    LEGACY_HIDDEN_COLUMNS,
    NUMERIC_COLUMNS,
)

from dashboard.cpi import (
    ROLE_CONFIG,
    attach_cpi_columns,
    build_cpi_explanation,
    calculate_match_cpi,
)
from dashboard.jobs import (
    DASHBOARD_JOBS_DIR,
    EXPORT_JOBS,
    EXPORT_LOCK,
    run_export_job,
)
from dashboard.store import (
    ITEM_COLUMNS,
    QUEUE_SHORT,
    SR_QUEUES,
    TRINKET_IDS,
    Store,
    account_from_filename,
    build_cpi_export_content,
    combine_frames,
    dataframe_to_csv_bytes,
    dataframe_to_records,
    dataframe_to_xlsx_buffer,
    dataset_meta,
    list_csv_files,
    main_account,
    queue_short,
    read_csv_file,
    region_from_match_id,
    split_item_slots,
)

warnings.filterwarnings("ignore", category=pd.errors.PerformanceWarning)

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


# ---------------------------------------------------------------------------
# Compatibility wrappers bound to the current module-level paths
# ---------------------------------------------------------------------------


def read_params() -> dict:
    return _core_read_params(PARAMS_FILE)


def current_settings() -> dict:
    return _core_current_settings(PARAMS_FILE)


def validate_settings(settings: dict) -> str | None:
    return _core_validate_settings(settings)


def update_params_file(settings: dict) -> dict:
    return _core_update_params_file(settings, PARAMS_FILE)


# ---------------------------------------------------------------------------
# DataDragon metadata
# ---------------------------------------------------------------------------

_ddragon_version_cache: tuple[float | None, str] | None = None


def ddragon_version() -> str:
    """Return the newest cached DataDragon version.

    The exporter refreshes ``versions.json`` when a new patch is published.
    Re-read it whenever its mtime changes so a long-running dashboard picks up
    the new version instead of serving stale champion/item metadata forever.
    """
    global _ddragon_version_cache

    versions_path = DDRAGON_DIR / "versions.json"
    try:
        mtime: float | None = versions_path.stat().st_mtime
    except OSError:
        mtime = None

    if (
        mtime is not None
        and _ddragon_version_cache is not None
        and _ddragon_version_cache[0] == mtime
    ):
        return _ddragon_version_cache[1]

    if versions_path.exists():
        try:
            versions = json.loads(versions_path.read_text(encoding="utf-8"))
            if versions:
                version = str(versions[0])
                _ddragon_version_cache = (mtime, version)
                return version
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
            version = dirs[0].name
            _ddragon_version_cache = (mtime, version)
            return version

    version = "14.21.1"
    _ddragon_version_cache = (mtime, version)
    return version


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


def _build_spell_images(spell_data: dict) -> dict[str, str]:
    """Map spell name -> standard icon filename.

    DataDragon contains duplicate spell names for alternate modes (for
    example ``SummonerFlash_Jade.png`` or ``SummonerCherryFlash.png``).
    Keep the lowest-keyed base entry so the dashboard shows the standard
    Summoner's Rift icon.
    """
    candidates: dict[str, list[tuple[int, int, str]]] = {}
    for value in spell_data.values():
        name = value.get("name")
        image = (value.get("image") or {}).get("full")
        if not name or not image:
            continue
        try:
            key = int(value.get("key", 10**9))
        except (TypeError, ValueError):
            key = 10**9
        # Prefer base entries with lower key and no mode suffix in filename.
        has_suffix = 1 if "_" in Path(image).stem else 0
        candidates.setdefault(name, []).append((key, has_suffix, image))
    return {
        name: min(options)[2] for name, options in candidates.items()
    }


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

    spell_images = _build_spell_images(spell_data)
    used_spells = set()
    for column in ("summoner_spell_1", "summoner_spell_2"):
        if column in df.columns:
            used_spells.update(
                str(v) for v in df[column].dropna().unique() if str(v)
            )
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
        name: {
            "icon": f"https://ddragon.leagueoflegends.com/cdn/img/{rune_icons[name]}"
        }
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
# Flask application factory
# ---------------------------------------------------------------------------


def create_app(exports_dir: Path | None = None, params_file: Path | None = None):
    flask_app = Flask(
        __name__,
        static_folder=str(STATIC_DIR),
        static_url_path="/static",
    )
    flask_app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
    local_store = Store(exports_dir=exports_dir, params_file=params_file)
    flask_app.store = local_store

    def get_store() -> Store:
        # For the default module-level app keep using the module-global
        # `store` so monkeypatching dashboard.app.store works in tests.
        if exports_dir is None and params_file is None:
            return store
        return local_store

    def get_exports_dir() -> Path:
        if exports_dir is not None:
            return Path(exports_dir)
        return Path(EXPORTS_DIR)

    def get_params_file() -> Path:
        if params_file is not None:
            return Path(params_file)
        return Path(PARAMS_FILE)

    def meta_for(dataset: str, df: pd.DataFrame) -> dict:
        return dataset_meta(dataset, df, params_file=get_params_file())

    @flask_app.after_request
    def no_cache_api(response):
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @flask_app.get("/")
    def index():
        return send_from_directory(STATIC_DIR, "index.html")

    @flask_app.get("/api/datasets")
    def api_datasets():
        files = list_csv_files(get_exports_dir())
        if not files:
            return jsonify({"datasets": [], "default": None})

        datasets = []
        for path in files:
            try:
                df = get_store().file(path.name)
            except Exception:
                continue
            if df.empty:
                continue
            datasets.append(meta_for(path.name, df))

        all_df = get_store().all()
        if not all_df.empty:
            datasets.insert(0, meta_for("__all__", all_df))

        main_df = get_store().main_account()
        if not main_df.empty:
            datasets.insert(1, meta_for("__main__", main_df))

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

    @flask_app.get("/api/data")
    def api_data():
        dataset = request.args.get("dataset") or "__all__"
        try:
            df = get_store().get(dataset)
        except KeyError:
            return jsonify({"error": "Dataset not found"}), 404

        if df.empty:
            return jsonify({"error": "Dataset is empty"}), 404

        records = dataframe_to_records(df)
        columns = list(records[0].keys()) if records else []
        return jsonify(
            {
                "dataset": dataset,
                "dataset_meta": meta_for(dataset, df),
                "params_account": _core_read_params(get_params_file()).get(
                    "riot_id"
                ),
                "matches": records,
                "meta": build_meta(df),
                "columns": columns,
            }
        )

    @flask_app.post("/api/export")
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
                        {
                            "error": (
                                f"Дата {label} должна быть в формате YYYY-MM-DD."
                            )
                        }
                    ),
                    400,
                )
        if start_date and end_date and start_date > end_date:
            return (
                jsonify({"error": "Дата начала периода позже даты окончания."}),
                400,
            )

        try:
            df = get_store().get(dataset)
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

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        if fmt == "xlsx":
            buffer = dataframe_to_xlsx_buffer(df)
            return send_file(
                buffer,
                mimetype=(
                    "application/vnd.openxmlformats-officedocument."
                    "spreadsheetml.sheet"
                ),
                as_attachment=True,
                download_name=f"lol_matches_{stamp}.xlsx",
            )

        csv_bytes = dataframe_to_csv_bytes(df)
        return send_file(
            _bytes_io(csv_bytes),
            mimetype="text/csv; charset=utf-8",
            as_attachment=True,
            download_name=f"lol_matches_{stamp}.csv",
        )

    @flask_app.get("/api/settings")
    def api_settings():
        return jsonify(
            {
                "settings": _core_current_settings(get_params_file()),
                "params_file": str(get_params_file()),
            }
        )

    @flask_app.post("/api/settings")
    def api_save_settings():
        payload = request.get_json(silent=True) or {}
        settings = {
            key: str(payload.get(key, "")).strip() for key in SETTINGS_KEYS
        }
        error = _core_validate_settings(settings)
        if error:
            return jsonify({"error": error}), 400
        saved = _core_update_params_file(settings, get_params_file())
        return jsonify({"ok": True, "settings": saved})

    @flask_app.post("/api/export/run")
    def api_export_run():
        payload = request.get_json(silent=True) or {}
        settings = {
            key: str(payload.get(key, "")).strip() for key in SETTINGS_KEYS
        }
        error = _core_validate_settings(settings)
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
                settings = _core_update_params_file(
                    settings, get_params_file()
                )
                config_path = get_params_file()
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

    @flask_app.get("/api/export/status/<job_id>")
    def api_export_status(job_id: str):
        job = EXPORT_JOBS.get(job_id)
        if job is None:
            return jsonify({"error": "Job not found"}), 404
        return jsonify(job)

    @flask_app.post("/api/cpi-export")
    def api_cpi_export():
        payload = request.get_json(silent=True) or {}
        dataset = payload.get("dataset") or "__all__"
        ids = payload.get("ids")
        start_date = str(payload.get("start_date") or "").strip()
        end_date = str(payload.get("end_date") or "").strip()
        fmt = str(payload.get("format") or "csv_ext").lower()

        try:
            df = get_store().get(dataset)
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

        extension, content = build_cpi_export_content(rows, fmt)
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

    @flask_app.post("/api/shutdown")
    def api_shutdown():
        threading.Timer(0.5, shutdown_server).start()
        return jsonify({"ok": True})

    @flask_app.get("/favicon.ico")
    def favicon():
        if ICON_PATH.exists():
            return send_file(ICON_PATH, mimetype="image/x-icon")
        return ("", 204)

    return flask_app


def _bytes_io(data: bytes):
    import io

    return io.BytesIO(data)


store = Store()
app = create_app()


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
