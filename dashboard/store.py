"""CSV dataset loading, normalization, caching and export helpers."""

from __future__ import annotations

from datetime import datetime, timezone
import io
import json
import math
from pathlib import Path
import re
import sys
import warnings

import pandas as pd

from match_core.config import read_params
from match_core.schema import (
    BOOL_COLUMNS,
    COLUMN_RENAMES,
    LEGACY_HIDDEN_COLUMNS,
    NUMERIC_COLUMNS,
)

from .cpi import (
    ROLE_CONFIG,
    attach_cpi_columns,
    build_cpi_explanation,
    calculate_match_cpi,
)

warnings.filterwarnings("ignore", category=pd.errors.PerformanceWarning)

LOCAL_TZ = datetime.now().astimezone().tzinfo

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
SR_QUEUES = {400, 420, 430, 440, 490}


def _active_app_attr(name: str, default):
    """Resolve a path attribute from the active dashboard module.

    Tests and callers can monkeypatch ``dashboard.app.EXPORTS_DIR`` or
    ``PARAMS_FILE``; looking the value up at call time keeps Store and helper
    functions in sync with those patches.
    """
    for module_name in ("dashboard.app", "__main__"):
        module = sys.modules.get(module_name)
        if module is not None and hasattr(module, name):
            return getattr(module, name)
    return default


def resolve_exports_dir(exports_dir: Path | None = None) -> Path:
    if exports_dir is not None:
        return Path(exports_dir)
    return Path(
        _active_app_attr(
            "EXPORTS_DIR",
            Path(__file__).resolve().parents[1] / "exports",
        )
    )


def resolve_params_file(params_file: Path | None = None) -> Path:
    if params_file is not None:
        return Path(params_file)
    return Path(
        _active_app_attr(
            "PARAMS_FILE",
            Path(__file__).resolve().parents[1] / "params.txt",
        )
    )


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

    for old_name, new_name in COLUMN_RENAMES.items():
        if old_name in df.columns:
            if new_name in df.columns:
                df = df.drop(columns=[old_name])
            else:
                df = df.rename(columns={old_name: new_name})

    hidden = [c for c in LEGACY_HIDDEN_COLUMNS if c in df.columns]
    if hidden:
        df = df.drop(columns=hidden)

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

    # Tri-state booleans (True / False / None) must keep missing values.
    for column in ("first_dragon_presence", "first_voidgrubs_presence"):
        if column in df.columns:
            def _parse_tristate(value):
                if value is None:
                    return None
                try:
                    if pd.isna(value):
                        return None
                except (TypeError, ValueError):
                    pass
                if isinstance(value, bool):
                    return value
                text = str(value).strip().lower()
                if text in ("true", "1", "yes", "y"):
                    return True
                if text in ("false", "0", "no", "n"):
                    return False
                return None

            df[column] = df[column].map(_parse_tristate)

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


SESSION_GAP_LIMIT_MINUTES = 150.0


def recompute_session_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """Recalculate session columns chronologically across merged datasets.

    Exporter session counters are computed per export batch, so a batch with a
    single match always reports game #1. When several exports are merged in
    the dashboard they need to be recomputed as one continuous history.
    """
    if df.empty or "game_start_timestamp" not in df.columns:
        return df
    if "duration_seconds" not in df.columns:
        return df

    work = df.copy()
    starts = pd.to_numeric(work["game_start_timestamp"], errors="coerce")
    durations = pd.to_numeric(
        work["duration_seconds"], errors="coerce"
    ).fillna(0)
    session_numbers = pd.Series(pd.NA, index=work.index, dtype="Int64")
    gaps = pd.Series(float("nan"), index=work.index, dtype="float64")

    order = starts[starts.notna()].sort_values(kind="mergesort").index
    session_num = 1
    last_end_ts = None
    for idx in order:
        start_ts = float(starts.loc[idx])
        end_ts = start_ts + float(durations.loc[idx]) * 1000.0
        if last_end_ts is None:
            session_numbers.loc[idx] = 1
        else:
            diff_minutes = round((start_ts - last_end_ts) / 60000.0, 1)
            if diff_minutes > SESSION_GAP_LIMIT_MINUTES:
                session_num = 1
            else:
                session_num += 1
                gaps.loc[idx] = max(0.0, diff_minutes)
            session_numbers.loc[idx] = session_num
        last_end_ts = end_ts

    work["game_number_in_session"] = session_numbers
    work["minutes_since_last_game"] = gaps
    return work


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
    df = recompute_session_metrics(df)
    df = df.sort_values(
        "game_start_timestamp", ascending=False, na_position="last"
    ).reset_index(drop=True)
    return df


def list_csv_files(exports_dir: Path | None = None) -> list[Path]:
    directory = resolve_exports_dir(exports_dir)
    if not directory.exists():
        return []
    files: list[Path] = []
    for path in directory.glob("*.csv"):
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

    def __init__(
        self,
        exports_dir: Path | None = None,
        params_file: Path | None = None,
    ) -> None:
        self._exports_dir = Path(exports_dir) if exports_dir is not None else None
        self._params_file = Path(params_file) if params_file is not None else None
        self._signature: tuple | None = None
        self._files: dict[str, pd.DataFrame] = {}
        self._all: pd.DataFrame | None = None
        self._main: pd.DataFrame | None = None

    def exports_dir(self) -> Path:
        if self._exports_dir is not None:
            return self._exports_dir
        return resolve_exports_dir()

    def params_file(self) -> Path:
        if self._params_file is not None:
            return self._params_file
        return resolve_params_file()

    def signature(self) -> tuple:
        return tuple(
            (p.name, p.stat().st_mtime_ns, p.stat().st_size)
            for p in list_csv_files(self.exports_dir())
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
            path = next(
                (
                    p
                    for p in list_csv_files(self.exports_dir())
                    if p.name == name
                ),
                None,
            )
            if path is None:
                raise KeyError(name)
            self._files[name] = read_csv_file(path)
        return self._files[name]

    def all(self) -> pd.DataFrame:
        self.refresh()
        if self._all is None:
            frames = [
                self.file(p.name)
                for p in list_csv_files(self.exports_dir())
            ]
            self._all = combine_frames(frames)
        return self._all

    def main_account(self) -> pd.DataFrame:
        self.refresh()
        if self._main is None:
            account = read_params(self.params_file()).get("riot_id")
            frames = []
            if account:
                for path in list_csv_files(self.exports_dir()):
                    df = self.file(path.name)
                    if df.empty:
                        continue
                    if (
                        dataset_meta(
                            path.name, df, params_file=self.params_file()
                        )["account"].lower()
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


def main_account(
    store: Store | None = None, params_file: Path | None = None
) -> pd.DataFrame:
    active_store = store or Store(params_file=params_file)
    return active_store.main_account()


# ---------------------------------------------------------------------------
# Metadata
# ---------------------------------------------------------------------------


def account_from_filename(
    name: str, params_file: Path | None = None
) -> str:
    stem = Path(name).stem
    if not stem.startswith("stats_"):
        params = read_params(resolve_params_file(params_file))
        if params.get("riot_id"):
            return params["riot_id"]
        return stem
    stem = stem[6:]
    while re.search(r"_\d{8}_\d{6}$", stem):
        stem = re.sub(r"_\d{8}_\d{6}$", "", stem)
    stem = re.sub(
        r"_(?:solo|ranked|normal|both|all)_from_\d{8}"
        r"(?:_\d{8})?(?:_\d{6})?$",
        "",
        stem,
    )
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


def dataset_meta(
    dataset: str,
    df: pd.DataFrame,
    params_file: Path | None = None,
) -> dict:
    params = read_params(resolve_params_file(params_file))
    if dataset == "__all__":
        account = params.get("riot_id") or "All accounts"
        label = "All CSV (deduped)"
    elif dataset == "__main__":
        account = params.get("riot_id") or "Main account"
        label = "Main account (all CSVs)"
    else:
        account = account_from_filename(dataset, params_file=params_file)
        label = dataset

    rows = len(df)
    wins = int(df["win"].sum()) if rows and "win" in df.columns else 0
    start = df["match_date_local"].min() if rows else None
    end = df["match_date_local"].max() if rows else None
    mtime = (
        df["source_mtime"].max()
        if rows and "source_mtime" in df.columns
        else None
    )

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
# Record / export helpers
# ---------------------------------------------------------------------------


def queue_short(row: dict) -> str:
    try:
        qid = int(row.get("queue_id") or 0)
    except (TypeError, ValueError):
        qid = 0
    return QUEUE_SHORT.get(qid) or str(row.get("queue_name") or "Other")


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

    item_values = (
        work[[f"item{i}" for i in range(8)]]
        .fillna(0)
        .astype(int)
        .values.tolist()
    )
    split_items = [split_item_slots(values) for values in item_values]
    work["items"] = [items for items, _ in split_items]
    work["trinket"] = [trinket for _, trinket in split_items]

    drop = [
        column
        for column in ("source_file", "source_mtime", "_non_null")
        if column in work.columns
    ]
    work = work.drop(columns=drop)

    # pandas to_json() converts tz-aware timestamps to UTC, which makes
    # match_date_local indistinguishable from match_date_utc. Serialize
    # these columns ourselves to preserve their offsets.
    for column in ("match_date_utc", "match_date_local"):
        if column in work.columns and pd.api.types.is_datetime64_any_dtype(
            work[column]
        ):
            work[column] = work[column].map(
                lambda value: value.isoformat() if pd.notna(value) else None
            )

    return json.loads(
        work.to_json(orient="records", date_format="iso", force_ascii=False)
    )


def dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")


def dataframe_to_xlsx_buffer(df: pd.DataFrame) -> io.BytesIO:
    excel_df = df.copy()
    for column in excel_df.columns:
        if isinstance(excel_df[column].dtype, pd.DatetimeTZDtype):
            excel_df[column] = excel_df[column].dt.tz_localize(None)
    buffer = io.BytesIO()
    excel_df.to_excel(buffer, index=False)
    buffer.seek(0)
    return buffer


def build_cpi_export_content(
    rows: list[dict], fmt: str = "csv_ext"
) -> tuple[str, str]:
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
        return "csv", "\n".join(lines) + "\n"
    if fmt == "csv":
        lines = ["match_id,cpi"]
        for row in rows:
            lines.append(f"{row.get('match_id')},{cell(row.get('score'))}")
        return "csv", "\n".join(lines) + "\n"
    lines = []
    for row in rows:
        score = row.get("score")
        score_text = (
            "—" if score is None or pd.isna(score) else f"{float(score):.1f}"
        )
        lines.append(f"{row.get('match_id')} -- {score_text}")
    return "txt", "\n".join(lines) + "\n"
