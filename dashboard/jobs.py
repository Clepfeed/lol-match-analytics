"""Background export job tracking and subprocess orchestration."""

from __future__ import annotations

from datetime import datetime, timezone
import os
from pathlib import Path
import re
import subprocess
import sys
import threading

BASE_DIR = Path(__file__).resolve().parents[1]
DASHBOARD_JOBS_DIR = BASE_DIR / ".cache" / "dashboard_jobs"
EXPORT_JOBS: dict[str, dict] = {}
EXPORT_LOCK = threading.Lock()


def build_export_command(
    mode: str,
    config_path: Path,
    options: dict | None = None,
    base_dir: Path = BASE_DIR,
) -> list[str]:
    options = options or {}
    script_name = "main_date_range.py" if mode == "date_range" else "main.py"
    command = [
        sys.executable,
        str(base_dir / script_name),
        "--config",
        str(config_path),
        "--non-interactive",
    ]
    if mode == "date_range":
        if options.get("start_date"):
            command += ["--start-date", str(options["start_date"])]
        if options.get("end_date"):
            command += ["--end-date", str(options["end_date"])]
        if options.get("queue"):
            command += ["--queue", str(options["queue"])]
    return command


def _resolve_jobs_registry(jobs: dict[str, dict] | None) -> dict[str, dict]:
    if jobs is not None:
        return jobs
    for module_name in ("dashboard.app", "__main__"):
        module = sys.modules.get(module_name)
        if module is not None and hasattr(module, "EXPORT_JOBS"):
            return module.EXPORT_JOBS
    return EXPORT_JOBS


def run_export_job(
    job_id: str,
    config_path: Path,
    *,
    jobs: dict[str, dict] | None = None,
    base_dir: Path | None = None,
) -> None:
    registry = _resolve_jobs_registry(jobs)
    job = registry[job_id]
    job["status"] = "running"
    job["started_at"] = datetime.now(timezone.utc).isoformat()

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUNBUFFERED"] = "1"

    mode = job.get("mode") or "count"
    settings = job.get("options") or {}
    command = build_export_command(
        mode,
        config_path,
        settings,
        base_dir=base_dir or BASE_DIR,
    )

    try:
        process = subprocess.Popen(
            command,
            cwd=str(base_dir or BASE_DIR),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
        )
        job["pid"] = getattr(process, "pid", None)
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
        returncode = process.wait()
        if returncode is None:
            returncode = getattr(process, "returncode", 0)
        job["returncode"] = returncode
        job["status"] = "done" if returncode == 0 else "error"
    except Exception as exc:
        job["status"] = "error"
        job["error"] = str(exc)
        job["lines"].append(f"[ERROR] {exc}")
    finally:
        job["finished_at"] = datetime.now(timezone.utc).isoformat()
