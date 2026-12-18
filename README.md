# LoL Match Analytics

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.1-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![pandas](https://img.shields.io/badge/pandas-2.2-150458?logo=pandas&logoColor=white)](https://pandas.pydata.org/)
[![Chart.js 4.4](https://img.shields.io/badge/Chart.js-4.4-FF6384?logo=chartdotjs&logoColor=white)](https://www.chartjs.org/)
[![Riot API](https://img.shields.io/badge/Riot_API-account--v1_%2B_match--v5-D32936)](https://developer.riotgames.com/apis)
[![pytest](https://img.shields.io/badge/tested_with-pytest-0A9EDC?logo=pytest&logoColor=white)](https://pytest.org/)

LoL Match Analytics is a local-first toolkit for collecting, enriching, and exploring League of Legends match history. It fetches matches through the Riot API, caches raw JSON and Data Dragon assets on disk, computes a rich per-match metric set and a five-factor performance index (CPI), exports CSV/XLSX reports, and serves an interactive Flask dashboard backed by Chart.js.

## Key Features

- **Riot API collection**: resolves players via `account-v1`, downloads match history and full match details via `match-v5`, and pulls match timelines for minute-by-minute context.
- **Polite rate limiting & caching**: a custom sliding-window rate limiter enforces 1-second and 120-second request windows (18 req/s and 94 req/2 min, keeping headroom below Riot limits), honors `429 Retry-After`, and retries transient network/server errors with backoff. Raw matches, timelines, and Data Dragon assets are cached in `.cache/` to avoid repeat downloads.
- **110+ engineered metrics**: per-match stats covering laning, economy, combat, vision, objectives, deaths, item spikes, level-6 timings, gold/CS/level differences at 15 and 31 minutes, team context, and more.
- **CPI (Composite Performance Index)**: a role-aware five-factor score built from Laning (L), Economy (E), Combat (C), Discipline (D), and Objectives (O), with role-specific weights, weak-link penalties, and team-context adjustments.
- **Interactive dashboard**: Flask backend plus Vanilla JS and Chart.js 4.4 for dataset selection, filtering, sorting, winrate/KDA/CS/damage charts, champion and role analytics, full match drill-downs with CPI breakdowns, theme palettes, and CSV/XLSX/CPI exports.
- **System tray support**: optional background mode with `pystray` and a tray icon (powered by Pillow), including a hidden Windows launcher that redirects output to a log file.
- **CSV/XLSX export**: every collected match is exported to both CSV and Excel workbooks in `exports/`, and the dashboard can export filtered or selected rows.

## Architecture & Data Flow

```text
Riot API (account-v1, match-v5)
        |
        v
Rate Limiter & Cache  <---- Data Dragon assets (.cache/ddragon)
(1s / 120s windows)
        |
        v
Raw Match + Timeline JSON (.cache/matches, .cache/timelines)
        |
        v
Timeline / Metrics / CPI Pipeline (main.py, main_date_range.py)
        |
        v
CSV / XLSX exports (exports/)
        |
        v
Flask Dashboard + Chart.js (dashboard/app.py, dashboard/static/)
```

High-level path: `Riot API -> Rate Limiter & Cache -> Timeline/CPI Pipeline -> CSV/XLSX -> Flask Dashboard (Chart.js)`.

### Project Structure

```text
lol-match-analytics/
├── main.py                         # Collect latest matches by count
├── main_date_range.py              # Collect all matches in a date range
├── params.example.txt              # Configuration template
├── requirements.txt                # Python dependencies
├── LICENSE                         # MIT License
├── README.md
├── run.bat                         # Windows launcher (CLI)
├── run_date_range.bat              # Windows launcher (date-range CLI)
├── run_silent.vbs                  # Windows silent launcher with dialogs
├── dashboard/
│   ├── app.py                      # Flask backend, metrics, CPI, exports
│   ├── run_dashboard.bat           # Windows visible launcher
│   ├── run_dashboard_hidden.bat    # Windows tray launcher
│   ├── run_dashboard_hidden.vbs    # Windows hidden VBS wrapper
│   ├── stop_dashboard.bat          # Stop dashboard by PID file
│   └── static/
│       ├── index.html
│       ├── app.js                  # Vanilla JS UI logic
│       ├── styles.css
│       ├── xayah.ico               # Tray / favicon icon
│       └── vendor/
│           └── chart.umd.min.js    # Chart.js 4.4.1
├── tests/
│   ├── conftest.py
│   ├── test_config.py              # Config parsing and filename tests
│   └── test_timeline.py            # Offline timeline parser tests
└── docs/
    └── images/                     # UI screenshots for README
```

## Screenshots

![Dashboard overview](docs/images/dashboard_overview.png)

*Dashboard overview: profile summary, charts, filters, and match history.*

![Match details with CPI breakdown](docs/images/match_details_cpi.png)

*Match details: team compositions, timeline-derived metrics, and the five-factor CPI breakdown.*

## Quick Start

### Prerequisites

- **Python 3.11+**
- A **Riot API key** from the [Riot Developer Portal](https://developer.riotgames.com/). Development keys expire every 24 hours; apply for a production key if you need longer-lived access.

### 1. Install dependencies

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure `params.txt`

```bash
cp params.example.txt params.txt
# Windows: copy params.example.txt params.txt
```

Open `params.txt` and set at least:

```ini
api_key=<YOUR_RIOT_API_KEY>
riot_id=Player#TAG
count=20
queue=solo
```

`params.txt` is ignored by Git and must never be committed. You can also pass configuration with `--config <file>` or environment variables such as `RIOT_API_KEY`. Priority order: CLI arguments > config file > environment variables > interactive prompts.

### 3. Run the CLI

Collect the latest N matches:

```bash
python main.py --config params.txt
```

Collect all matches in a date range (inclusive, local dates):

```bash
python main_date_range.py --config params.txt --start-date 2026-08-27 --end-date 2026-12-15 --queue ranked
```

Useful options include `--count`, `--queue` (`solo`, `ranked`, `normal`, `both`, `all`), `--output`, and `--non-interactive`. Results are written to `exports/` as CSV and XLSX.

### 4. Run the dashboard

```bash
python dashboard/app.py
```

The dashboard reads every CSV in `exports/`, serves the UI at `http://127.0.0.1:8765` by default, and opens it in your browser. Useful flags: `--port 8765`, `--no-browser`, and `--tray`. Raw Riot cache and the PID file live in `.cache/`, and logs go to `logs/`.

### 5. Run tests

```bash
python -m pytest -q
```

The test suite is offline and does not require a Riot API key.

### Windows Launchers

The `.bat` and `.vbs` files are **Windows-only** convenience launchers:

- `run.bat` — interactive CLI export.
- `run_date_range.bat` — date-range CLI export.
- `run_silent.vbs` — silent run with completion/error dialogs.
- `dashboard\run_dashboard.bat` — dashboard with a visible console.
- `dashboard\run_dashboard_hidden.bat` — tray mode without a console window.
- `dashboard\stop_dashboard.bat` — stop the background dashboard via `.cache/dashboard.pid`.

The Python CLI and Flask dashboard are cross-platform: on macOS and Linux, invoke `python main.py`, `python main_date_range.py`, and `python dashboard/app.py` directly.

## Legal & Security

**Riot Games Fan Content Disclaimer:** LoL Match Analytics isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games and all associated properties are trademarks or registered trademarks of Riot Games, Inc.

**Security notes:**

- Never commit `params.txt`, `riot_params.txt`, `.env` files, API keys, exports, logs, backups, or cache files. `.gitignore` excludes local secrets and generated data.
- Collected match data can contain other players' Riot IDs and match identifiers. Handle exports and cached JSON responsibly and follow the [Riot Games API policies](https://developer.riotgames.com/policies/general).
- If an API key is accidentally exposed, revoke it in the Riot Developer Portal and replace it immediately.

## License

Released under the [MIT License](LICENSE). Copyright (c) 2026 Alexey Shamyna.
