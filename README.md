# LoL Match Analytics

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.1-000000?logo=flask&logoColor=white)](https://flask.palletsprojects.com/)
[![pandas](https://img.shields.io/badge/pandas-2.2-150458?logo=pandas&logoColor=white)](https://pandas.pydata.org/)
[![Chart.js 4.4](https://img.shields.io/badge/Chart.js-4.4-FF6384?logo=chartdotjs&logoColor=white)](https://www.chartjs.org/)
[![Riot API](https://img.shields.io/badge/Riot_API-account--v1_%2B_match--v5-D32936)](https://developer.riotgames.com/apis)
[![pytest](https://img.shields.io/badge/tested_with-pytest-0A9EDC?logo=pytest&logoColor=white)](https://pytest.org/)
[![Tests](https://github.com/Clepfeed/lol-match-analytics/actions/workflows/tests.yml/badge.svg)](https://github.com/Clepfeed/lol-match-analytics/actions/workflows/tests.yml)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](https://www.gnu.org/licenses/agpl-3.0)

LoL Match Analytics is a local-first toolkit for collecting, enriching, and exploring League of Legends match history. It fetches matches through the Riot API, caches raw JSON and Data Dragon assets on disk, computes a rich per-match metric set and a five-factor performance index (CPI), exports CSV/XLSX reports safely, and serves an interactive Flask dashboard backed by Chart.js.

## Key Features

- **Riot API collection**: resolves players via `account-v1`, downloads match history and full match details via `match-v5`, and pulls match timelines for minute-by-minute context.
- **Account cache & region control**: resolved `puuid` and match-region pairs are cached for 24 hours in `.cache/accounts.json`. An explicit match cluster (`europe`, `americas`, `asia`, `sea`) can be supplied via `region=` in `params.txt` or `--region` to skip auto-detection.
- **Polite rate limiting & caching**: a custom sliding-window rate limiter enforces 1-second and 120-second request windows (18 req/s and 94 req/2 min, keeping headroom below Riot limits), honors `429 Retry-After`, and retries transient network/server errors with backoff. Raw matches, timelines, accounts, and Data Dragon assets are written atomically to `.cache/` to avoid truncated files.
- **Resilient exports**: every collected match is exported to CSV and Excel workbooks in `exports/`. CSV and JSON writes are atomic, progress backups are saved every 25 matches to `backups/`, `Ctrl+C` produces a `_partial` export instead of losing collected matches, and an Excel failure no longer prevents the CSV from being saved.
- **195-column engineered telemetry**: per-match stats covering laning, economy, combat, vision, objectives, deaths, item spikes, level-6 timings, gold/CS/level differences at 15 and 31 minutes, opponent context, team-context gold diffs, kill and objective bounties, plus new lane-pressure 0–15m, Challenges-based early tempo/mechanics, and death-cost/reset/macro metrics.
- **Clean telemetry CSV**: exporters never write CPI/score columns to `stats_*.csv`; CPI is computed only in the dashboard and exported separately via CPI export.
- **Timeline precision**: timeline frames are matched by real timestamps (nearest frame within 30 seconds for 15m/31m snapshots, at-or-before frame for unspent gold on death), `reached_31m` requires an actual frame near 31 minutes, and objective death timing accounts for Horde and Atakhan.
- **Team bounty tracking**: extracts personal shutdowns, team kill bounties, whether the player was present in fights around teammates' shutdowns, objective bounties, and team bounty presence percentage.
- **CPI (Composite Performance Index)**: a role-aware five-factor score built from Laning (L), Economy (E), Combat (C), Discipline (D), and Objectives (O), with role-specific weights, weak-link penalties, team-context adjustments, plate modifiers, death-weighted reset penalties, clutch-bounty impact, and objective comeback bonuses.
- **Interactive dashboard**: Flask backend plus Vanilla JS and Chart.js 4.4 for dataset selection, filtering, sorting, winrate/KDA/CS/damage/CPI/telemetry charts, champion and role analytics (including all-stats champion view and CSV export with full / no-CPI / CPI-only variants), full match drill-downs with CPI breakdowns (including bounty impact), telemetry overview cards, lane-pressure / early-tempo / death-macro blocks, a **Скрыть 4v5 с АФК** filter, responsive W/L form pills, theme palettes, and CSV/XLSX/CPI exports.
- **System tray support**: optional background mode with `pystray` and a tray icon (powered by Pillow), including a hidden Windows launcher that redirects output to a log file.
- **Tested offline**: 72 pytest/unittest tests (+40 subtests) cover core schema validation, config parsing and CLI precedence, timeline parsing, timeline frame selection, team bounties, death timing, new telemetry metrics (SR zones, lane presence, event KP, Challenges, death-cost/macro, proportional death-overlap gold/CS, role-hint consistency, my-lane presence equality for TOP/MID/BOTTOM), champion CSV export variants (full / no-CPI / CPI-only), fallback/cache behavior, CPI, export schema parity, absence of CPI columns in exporter CSV, UI schema synchronization, Flask dashboard API endpoints, and dashboard account/dataset merging plus old/new CSV compatibility — no Riot API key required. CI runs them on GitHub Actions for Python 3.11 and 3.12 and checks the dashboard JavaScript syntax with `node --check`.
- **Schema parity**: the count exporter and date-range exporter share the same row builder, timeline parser, and session metrics, so both always write the same 195 columns in the same order; the dashboard handles both current and legacy CSV schemas.

## Architecture & Data Flow

```text
Riot API (account-v1, match-v5)
        |
        v
Account Cache (.cache/accounts.json, 24h TTL)
        |
        v
Rate Limiter & Cache  <---- Data Dragon assets (.cache/ddragon, 24h version TTL)
(1s / 120s windows)
        |
        v
Raw Match + Timeline JSON (.cache/matches, .cache/timelines)
        |
        v
Timeline / Metrics / CPI Pipeline (match_core/, thin main.py & main_date_range.py)
        |
        v
CSV / XLSX exports (exports/, backups/)
        |
        v
Flask Dashboard + Chart.js (dashboard/cpi.py, store.py, jobs.py, app.py + static/)
```

High-level path: `Riot API -> Account Cache -> Rate Limiter & Cache -> Timeline/CPI Pipeline -> CSV/XLSX -> Flask Dashboard (Chart.js)`.

### Shared Core & Dashboard Modules

- `match_core/schema.py` — single source of truth for the 195-column export schema, numeric/boolean column lists, legacy renames/hidden fields, and row order validation.
- `match_core/config.py` — shared `params.txt` parsing, aliases, API key normalization, environment loading and dashboard settings validation/persistence. Priority: CLI > `params.txt` > env (`.env`) > interactive prompt.
- `match_core/riot_api.py` — rate limiter, Riot API client, Data Dragon cache (24h TTL), account cache (`.cache/accounts.json`, 24h TTL), region detection and match-id iteration.
- `match_core/timeline.py` — timeline parser, 15m/31m frame snapshots, kill/objective bounties and shared game constants.
- `match_core/exporter.py` — row builder, tilt/session metrics, atomic CSV/XLSX export, backups every 25 matches and the shared `process_matches(...)` pipeline used by both CLI scripts.
- `dashboard/cpi.py` — role-aware CPI calculation, column attachment and explanations.
- `dashboard/store.py` — CSV loading/normalization (using `match_core.schema`), dataset caching, deduplication, account parsing and export helpers.
- `dashboard/jobs.py` — background export job status tracking and subprocess orchestration.
- `dashboard/app.py` — Flask app factory `create_app(...)`, routes, tray/server entry point and test-compatible re-exports.

### How CPI Is Calculated

```text
CPI = L×wL + E×wE + C×wC + D×wD + O×wO
      − weak-link penalty (if a pillar is below 30)
      + team context (smooth adjustment for ally strength at 15m)
```

- **L — Laning**: two-sided ally-context correction for `gold_diff_at_15` (Bot/Support/other roles), plate modifier `3·tanh(Δplates/2.5)`, item spike, early deaths, and a `+2.5` penalty for unanswered opponent roams.
- **E — Economy**: CS/min, GPM, DGR, and unspent gold at death with a death-weighted reset penalty (1 death is mild, 3+ deaths apply the full weight).
- **C — Combat**: DPM, KP, effective KDA, CC, front-line contribution, and clutch bounties. Bot/Mid weights are DPM `0.42` / KP `0.28` / KDA `0.24` / CC `0.06`; personal shutdowns add up to `+3` and team-bounty presence (60% = 0) adds up to `±3` as `cpi_bounty_adj`.
- **D — Discipline**: deaths per 30 minutes, objective deaths, solo/isolated deaths.
- **O — Objectives**: turret damage, plates, vision, dragons/barons/towers/voidgrubs/inhibitors, plus a comeback bonus for objective bounties when allies are behind at 15 minutes.
- **Team context**: a bonus when allies are behind; the penalty for strong allies applies only when base CPI is below 58.
- **Validity**: CPI is not calculated for remakes/short games under 10 minutes (600 seconds) or non-Summoner's Rift queues. Role weights: Bot `0.22/0.24/0.24/0.18/0.12`, Mid `0.22/0.20/0.28/0.16/0.14`, Top `0.24/0.18/0.22/0.16/0.20`, Jungle `0.18/0.15/0.29/0.16/0.22`, Support `0.18/0.05/0.30/0.17/0.30` (L/E/C/D/O). `56` is the Emerald-Diamond+ reference level; higher is better.

See the Wiki for the full [CPI & Metrics](https://github.com/Clepfeed/lol-match-analytics/wiki/CPI-and-Metrics) reference and [Patch Notes](https://github.com/Clepfeed/lol-match-analytics/wiki/Patch-Notes) history.

### Telemetry Metrics (195-column CSV)

The exporter writes only clean telemetry — no `cpi`, `score`, or `L/E/C/D/O` columns. All new metrics are computed from cached Match-v5 / Timeline-v5 JSON without extra Riot API requests; positional/lane metrics are `None` for non-Summoner's Rift queues.

- **Lane pressure 0–15m (SR 5v5)**: `ally_jg_top_presence_15_pct`, `ally_jg_mid_presence_15_pct`, `ally_jg_bot_presence_15_pct`, `enemy_jg_top_presence_15_pct`, `enemy_jg_mid_presence_15_pct`, `enemy_jg_bot_presence_15_pct`, `ally_sup_top_presence_15_pct`, `ally_sup_mid_presence_15_pct`, `ally_sup_bot_presence_15_pct`, `enemy_sup_top_presence_15_pct`, `enemy_sup_mid_presence_15_pct`, `enemy_sup_bot_presence_15_pct`; for laners, `ally_jg_my_lane_presence_15_pct`, `enemy_jg_my_lane_presence_15_pct`, `ally_sup_my_lane_presence_15_pct`, `enemy_sup_my_lane_presence_15_pct` mirror the corresponding `*_top/mid/bot_presence_15_pct` exactly, `my_lane_support_balance_15_pct = (ally_jg + ally_sup) − (enemy_jg + enemy_sup)`, and `ally_jg_my_lane_kp_15`, `enemy_jg_my_lane_kp_15`, `ally_sup_my_lane_kp_15`, `enemy_sup_my_lane_kp_15` are event-based kill/assist counts on the player's lane up to 15:00; self roam/pressure: `sup_roam_presence_15_pct`, `sup_mid_top_presence_15_pct`, `jg_lane_pressure_15_pct` (all use the same available-frames 2–14m denominator; `sup_mid_top` uses the same corridor/proximity logic as `ally_sup_mid + ally_sup_top`, and `sup_roam` excludes base frames and any frame on BOT corridor or within 2500 of the ADC).
- **Early tempo & mechanics (Challenges)**: `had_afk_teammate`, `lane_minions_first_10m`, `jungle_cs_first_10m`, `enemy_jg_monsters_stolen`, `scuttle_crab_kills`, `max_cs_adv_lane_opp`, `max_lvl_lead_lane_opp`, `early_laning_adv`, `laning_adv`, `effective_heal_and_shielding` (rounded to 1 decimal), `save_ally_from_death`, `immobilize_and_kill_with_ally`, `control_ward_river_enemy_half_pct` (normalized from `0..1` fraction to `0..100%`, rounded to 2 decimals), `vision_score_adv_lane_opp` (rounded to 3 decimals), `dodge_skillshots_small_window`, `land_skillshots_early`, `outnumbered_kills`, `kills_on_laners_early_jg`, `kills_on_other_lanes_early`, `epic_monster_steals`. When the `challenges` dict exists but Riot omitted a zero-valued key, missing keys default to `False`/`0`/`0.0` instead of `None`.
- **Death cost, resets & macro**: `dead_time_seconds`, `dead_time_pct`, `opp_cs_during_my_deaths`, `opp_gold_during_my_deaths` (opponent growth weighted by exact death-interval overlap with each minute frame, with respawn timers estimated by level and scaled to `totalTimeSpentDead`), `hoarding_1400g_minutes_pct`, `recalls_estimated_count`, `first_dragon_presence`, `first_voidgrubs_presence`, `enemy_half_presence_after_15_pct`, `avg_dist_to_nearest_ally_after_15`.

### Project Structure

```text
lol-match-analytics/
├── match_core/
│   ├── __init__.py
│   ├── schema.py                   # 195-column schema, numeric/bool lists, UI hidden fields
│   ├── config.py                   # params.txt, aliases, .env/API key, dashboard settings
│   ├── riot_api.py                 # rate limiter, Riot API client, caches, account identity
│   ├── timeline.py                 # timeline metrics, bounties, shared game constants
│   └── exporter.py                 # build_match_row, process_matches, atomic CSV/XLSX/backups
├── main.py                         # Thin CLI wrapper: collect latest matches by count
├── main_date_range.py              # Thin CLI wrapper: collect matches in a local date range
├── params.example.txt              # Configuration template
├── requirements.txt                # Python dependencies
├── pyproject.toml                  # pytest configuration
├── LICENSE                         # GNU AGPL-3.0
├── README.md
├── run.bat                         # Windows launcher (CLI)
├── run_date_range.bat              # Windows launcher (date-range CLI)
├── run_silent.vbs                  # Windows silent launcher with dialogs
├── .github/
│   └── workflows/
│       └── tests.yml               # GitHub Actions pytest + node --check workflow
├── dashboard/
│   ├── app.py                      # Flask app factory, routes, entry point, re-exports
│   ├── cpi.py                      # CPI formula, attachment and explanations
│   ├── store.py                    # CSV store, normalization, export helpers
│   ├── jobs.py                     # Export job status tracking and subprocess runner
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
│   ├── test_config.py              # Config parsing, aliases and filename tests
│   ├── test_cli.py                 # CLI flags, precedence and fallback opt-in tests
│   ├── test_timeline.py            # Offline timeline parser tests
│   ├── test_cpi.py                 # CPI formula and compatibility tests
│   ├── test_date_range.py          # Frames, bounties, death timing, cache/fallback tests
│   ├── test_export_schema.py       # 195-column schema contract for both exporters + dashboard ingestion
│   ├── test_telemetry.py           # SR zones, lane presence, Challenges, death/macro metrics, no-CPI CSV, old/new CSV
│   ├── test_ui_schema_sync.py      # 100% UI coverage of EXPORT_COLUMNS / no dead keys in app.js
│   ├── test_dashboard_api.py       # Flask API endpoints, settings, export jobs, legacy CSV
│   └── test_dashboard_datasets.py  # Account filename parsing and Main-account CSV merging
└── docs/
    └── images/                     # UI screenshots for README / Wiki
```

## Screenshots

![Dashboard overview](docs/images/dashboard_overview.png)

*Dashboard overview: profile summary, telemetry overview cards (lane pressure, early tempo/mechanics, death cost/macro), telemetry chart, aggregated stats, and the **Скрыть 4v5 с АФК** filter.*

![Match details with CPI breakdown](docs/images/match_details_cpi.png)

*Match details: CPI breakdown, lane pressure 0–15m (support/jungler presence, my-lane balance and event KP), early tempo & mechanics, death cost/resets/macro, team compositions, inventory, and timeline-derived metrics.*

![Match details telemetry lower blocks](docs/images/match_details_telemetry.png)

*Expanded match (continued): early tempo & mechanics (Challenges), death cost/resets/macro, bounties, and grouped metric cards.*

![Telemetry chart](docs/images/charts_telemetry.png)

*Performance charts switched to Telemetry: lane balance, support roam, jungle pressure, dead time, ward coverage, hoarding, enemy-half presence, ally distance, and recalls.*

More UI demonstrations — filters, multi-sort, champion pages, CPI export and explanation, fetch modal, palette, and charts — are available in the **[Screenshot Gallery](https://github.com/Clepfeed/lol-match-analytics/wiki/Screenshot-Gallery)** on the Wiki. Process diagrams live on dedicated Wiki pages: **[Data Collection Diagrams](https://github.com/Clepfeed/lol-match-analytics/wiki/Data-Collection-Diagrams)**, **[CPI Pipeline Diagrams](https://github.com/Clepfeed/lol-match-analytics/wiki/CPI-Pipeline-Diagrams)**, and **[Dashboard Flow Diagrams](https://github.com/Clepfeed/lol-match-analytics/wiki/Dashboard-Flow-Diagrams)**.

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
# region=europe   # optional: europe / americas / asia / sea
```

`params.txt` is ignored by Git and must never be committed. You can also pass configuration with `--config <file>` or environment variables such as `RIOT_API_KEY`. Priority order: CLI arguments > config file > environment variables > interactive prompts. For `main_date_range.py`, queue priority is `--queue` > `queue` from `params.txt` > `ranked`.

### 3. Run the CLI

Collect the latest N matches:

```bash
python main.py --config params.txt
```

Collect all matches in a date range (inclusive, local dates):

```bash
python main_date_range.py --config params.txt --start-date 2026-08-27 --end-date 2026-12-15 --queue ranked
```

Useful options include `--count`, `--queue` (`solo`, `ranked`, `normal`, `both`, `all`), `--region` (`europe`, `americas`, `asia`, `sea`), `--output`, and `--non-interactive`. If the server-side queue filter returns no matches, the unfiltered fallback is opt-in via `--allow-unfiltered-fallback` to avoid downloading unrelated queues. Results are written to `exports/` as CSV and XLSX; interrupted runs keep collected matches in a `_partial` export.

### 4. Run the dashboard

```bash
python dashboard/app.py
```

The dashboard reads every CSV in `exports/`, serves the UI at `http://127.0.0.1:8765` by default, and opens it in your browser. Useful flags: `--port 8765`, `--no-browser`, `--tray`, and `--hidden`. Raw Riot cache and the PID file live in `.cache/`, and logs go to `logs/`. The UI includes a responsive W/L form widget, inline CPI explanations, and a bounty/clutch modifier in match details.

### 5. Run tests

```bash
python -m pytest -q
```

The test suite is offline and does not require a Riot API key. GitHub Actions runs the same suite on every push and pull request to `main` for Python 3.11 and 3.12.

`tests/test_export_schema.py` is the schema contract: both exporters must write the same 195 columns in the same order as `match_core.schema.EXPORT_COLUMNS`, and the dashboard must read/merge both current and legacy CSV schemas. `tests/test_telemetry.py` covers SR zone classification, support/jungler lane presence 2–14m, event-based lane KP, strict equality of `*_my_lane_presence_15_pct` with `*_{top,mid,bot}_presence_15_pct` for TOP/MID/BOTTOM, support roam/mid-top consistency (bot bush is not roam), proportional death-overlap gold/CS, Challenges extraction/defaults/rounding, timeline process metrics, the absence of CPI/score columns in `main_date_range.py` CSV output, and dashboard compatibility with new and old CSVs. `tests/test_ui_schema_sync.py` verifies that every export column is either placed in `DETAIL_GROUPS` or explicitly listed in `DETAIL_HIDDEN_COLUMNS` / `UI_DETAIL_HIDDEN_COLUMNS`, with no dead keys in `app.js`.

**Checklist when adding a metric:**

1. Add the column to `EXPORT_COLUMNS` in `match_core/schema.py` (and to `NUMERIC_COLUMNS` or `BOOL_COLUMNS` as appropriate).
2. Populate it in `build_match_row` (or `parse_timeline_extended`) in `match_core/`; add tests in `tests/test_export_schema.py`, `tests/test_timeline.py` or `tests/test_cpi.py` as needed.
3. Decide where the UI shows it: add a labeled entry to `DETAIL_GROUPS` in `dashboard/static/app.js`, or list it in both `UI_DETAIL_HIDDEN_COLUMNS` (`match_core/schema.py`) and `DETAIL_HIDDEN_COLUMNS` (`app.js`).
4. If CPI or another dashboard metric consumes it, update `dashboard/cpi.py` and its tests.
5. Bump the `app.js?v=...` cache-buster in `dashboard/static/index.html` when JS changes, then run `python -m pytest -q` and `node --check dashboard/static/app.js`.
6. Update `README.md` / Wiki metric documentation if user-facing behavior changed.

### Windows Launchers

The `.bat` and `.vbs` files are **Windows-only** convenience launchers:

- `run.bat` — interactive CLI export.
- `run_date_range.bat` — date-range CLI export.
- `run_silent.vbs` — silent run with completion/error dialogs.
- `dashboard\run_dashboard.bat` — dashboard with a visible console.
- `dashboard\run_dashboard_hidden.bat` — tray mode without a console window.
- `dashboard\run_dashboard_hidden.vbs` — hidden VBS wrapper around the hidden launcher.
- `dashboard\stop_dashboard.bat` — stop the background dashboard via `.cache/dashboard.pid`.

The Python CLI and Flask dashboard are cross-platform: on macOS and Linux, invoke `python main.py`, `python main_date_range.py`, and `python dashboard/app.py` directly.

## Related Projects

- **[lol-ml-cpi-analyzer](https://github.com/Clepfeed/lol-ml-cpi-analyzer)** — a research laboratory for player-rating experiments built on the same match data: CPI heuristic benchmarks, baseline ML models, and validation metrics.

## Legal & Security

**Riot Games Legal Jibber Jabber notice:**

LoL Match Analytics was created under Riot Games' "Legal Jibber Jabber" policy using assets owned by Riot Games. Riot Games does not endorse or sponsor this project.

**Riot Games Fan Content Disclaimer:** LoL Match Analytics isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games and all associated properties are trademarks or registered trademarks of Riot Games, Inc.

**Security notes:**

- Never commit `params.txt`, `riot_params.txt`, `.env` files, API keys, exports, logs, backups, or cache files. `.gitignore` excludes local secrets and generated data.
- Collected match data can contain other players' Riot IDs and match identifiers. Handle exports and cached JSON responsibly and follow the [Riot Games API policies](https://developer.riotgames.com/policies/general).
- If an API key is accidentally exposed, revoke it in the Riot Developer Portal and replace it immediately.

## License

The original source code in this repository is licensed under the [GNU Affero General Public License v3.0](LICENSE) (`AGPL-3.0-only`). Copyright (c) 2026 Alexey Shamyna.

You are free to test, study, modify, and contribute to the project (including via pull requests), provided that any derivative work is distributed under the same license and its complete corresponding source code is made available, including when the work is offered to users over a network (AGPL-3.0 Section 13).

Commercial or closed-source use outside the terms of AGPL-3.0 is prohibited without separate permission from the author.

**Riot Games rights:** The GNU AGPL-3.0 license applies exclusively to the original source code of this project. All League of Legends game assets, names, icons, trademarks, and data belong to Riot Games, Inc. and are governed by Riot Games' Legal Jibber Jabber policy and the Riot Games API Terms. Any derivative work that uses Riot Games data or assets must also comply with Riot Games' rules.

**Third-party components:** The bundled Chart.js library in `dashboard/static/vendor/chart.umd.min.js` remains under its own MIT license.
