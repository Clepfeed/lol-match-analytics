import argparse
import bisect
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sys
import time
from urllib.parse import quote
import pandas as pd
import requests

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

OUTPUT_DIR = Path("exports")
CACHE_DIR = Path(".cache")
DDRAGON_CACHE_DIR = CACHE_DIR / "ddragon"
ACCOUNT_CACHE_FILE = CACHE_DIR / "accounts.json"
BACKUP_DIR = Path("backups")

MATCH_REGIONS = ["europe", "americas", "asia", "sea"]
# account-v1 has no 'sea' cluster (SEA accounts live on 'asia').
ACCOUNT_REGIONS = ["europe", "americas", "asia"]

DEFAULT_QUEUE = "ranked"
ACCOUNT_CACHE_TTL_SECONDS = 24 * 60 * 60
DDRAGON_VERSIONS_TTL_SECONDS = 24 * 60 * 60
FRAME_MATCH_TOLERANCE_MS = 30_000
BACKUP_EVERY_N_MATCHES = 25
FALLBACK_QUEUE_MODES = {"solo", "ranked", "normal"}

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
    "from_date": "start_date",
    "since": "start_date",
    "until_date": "end_date",
    "to_date": "end_date",
}


class RiotRateLimiter:

    def __init__(self, target_count: int):
        self.requests_1s = []
        self.requests_120s = []
        self.total_target = target_count
        self.downloaded_matches = 0

    def wait_before_request(self):
        now = time.monotonic()
        self.requests_1s = [t for t in self.requests_1s if now - t < 1.0]
        self.requests_120s = [t for t in self.requests_120s if now - t < 120.0]

        if len(self.requests_1s) >= 18:
            sleep_time = 1.05 - (now - self.requests_1s[0])
            if sleep_time > 0:
                time.sleep(sleep_time)
                now = time.monotonic()

        if len(self.requests_120s) >= 94:
            wait_time = math.ceil(121.0 - (now - self.requests_120s[0]))
            if wait_time > 0:
                done = (
                    f"{self.downloaded_matches}/{self.total_target}"
                    if self.total_target
                    else str(self.downloaded_matches)
                )
                print(
                    f"\n[RATE LIMIT PAUSE] Processed {done} matches."
                )
                print(
                    "Approaching Riot limit (100 req / 2 min). Waiting for window reset..."
                )
                for remaining in range(wait_time, 0, -1):
                    sys.stdout.write(
                        f"\r -> Resuming in: {remaining:02d} seconds... "
                    )
                    sys.stdout.flush()
                    time.sleep(1)
                print("\n[RESUMING] Continuing download!\n")
                now = time.monotonic()
                self.requests_120s = [
                    t for t in self.requests_120s if now - t < 120.0
                ]

        self.requests_1s.append(now)
        self.requests_120s.append(now)


def write_json_atomic(path: Path, data) -> None:
    """Write JSON via a temp file + os.replace so caches never get truncated."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(
        f"{path.name}.tmp.{os.getpid()}.{time.time_ns()}"
    )
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


class RiotApiClient:

    def __init__(self, api_key: str, limiter: RiotRateLimiter):
        self.session = requests.Session()
        self.session.headers.update({"X-Riot-Token": api_key.strip()})
        self.limiter = limiter
        self.item_prices = {}
        self.runes_map = {}
        self._init_data_dragon()

    def _ddragon_json(
        self, url: str, cache_path: Path, ttl_seconds: int | None = None
    ):
        """Load a DataDragon JSON file from disk, downloading it if needed.

        If ``ttl_seconds`` is set, an older cache file is refreshed from the
        network, but the stale local copy is still used as a safe fallback
        when the request fails.
        """
        cached_data = None
        if cache_path.exists():
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    cached_data = json.load(f)
                if ttl_seconds is None:
                    return cached_data
                age = time.time() - cache_path.stat().st_mtime
                if age < ttl_seconds:
                    return cached_data
            except Exception as e:
                print(
                    f"[!] Could not read cached DataDragon file "
                    f"{cache_path}: {e}"
                )
                cached_data = None

        try:
            response = self.session.get(url, timeout=10)
        except requests.RequestException as e:
            print(f"[!] DataDragon request failed for {url}: {e}")
            if cached_data is not None:
                print(f"[!] Falling back to cached DataDragon file: {cache_path}")
            return cached_data

        if response.status_code != 200:
            print(f"[!] DataDragon HTTP {response.status_code} for {url}")
            print(f"    Response: {response.text[:500]}")
            if cached_data is not None:
                print(f"[!] Falling back to cached DataDragon file: {cache_path}")
            return cached_data

        try:
            data = response.json()
        except ValueError:
            print(f"[!] DataDragon returned invalid JSON for {url}")
            return cached_data

        try:
            write_json_atomic(cache_path, data)
        except Exception as e:
            print(f"[!] Could not cache DataDragon file {cache_path}: {e}")

        return data

    def _init_data_dragon(self):
        try:
            versions = self._ddragon_json(
                "https://ddragon.leagueoflegends.com/api/versions.json",
                DDRAGON_CACHE_DIR / "versions.json",
                ttl_seconds=DDRAGON_VERSIONS_TTL_SECONDS,
            )
            latest_v = versions[0] if versions else "14.21.1"
            version_cache = DDRAGON_CACHE_DIR / latest_v

            # Предметы
            items_json = self._ddragon_json(
                f"https://ddragon.leagueoflegends.com/cdn/{latest_v}/data/en_US/item.json",
                version_cache / "item.json",
            )
            if items_json:
                items_data = items_json.get("data", {})
                for i_id, details in items_data.items():
                    total_gold = details.get("gold", {}).get("total", 0)
                    purchasable = details.get("gold", {}).get(
                        "purchasable", True
                    )
                    is_completed = (
                        total_gold >= 2200
                        and len(details.get("into", [])) == 0
                        and purchasable
                    )
                    self.item_prices[int(i_id)] = {
                        "name": details.get("name"),
                        "gold": total_gold,
                        "is_completed": is_completed,
                    }

            # Руны
            runes_json = self._ddragon_json(
                f"https://ddragon.leagueoflegends.com/cdn/{latest_v}/data/en_US/runesReforged.json",
                version_cache / "runesReforged.json",
            )
            if runes_json:
                for tree in runes_json:
                    for slot in tree.get("slots", []):
                        for rune in slot.get("runes", []):
                            self.runes_map[rune["id"]] = rune["name"]

            # Заклинания
            spells_json = self._ddragon_json(
                f"https://ddragon.leagueoflegends.com/cdn/{latest_v}/data/en_US/summoner.json",
                version_cache / "summoner.json",
            )
            if spells_json:
                spells_data = spells_json.get("data", {})
                for _, s_val in spells_data.items():
                    SPELL_MAP[int(s_val.get("key", 0))] = s_val.get("name")
        except Exception as e:
            print(f"[!] Warning: DataDragon init partial error: {e}")

    def request(self, url: str, max_attempts: int = 5) -> dict | list | None:
        for attempt in range(1, max_attempts + 1):
            self.limiter.wait_before_request()
            try:
                response = self.session.get(url, timeout=15)
            except requests.RequestException as e:
                print(
                    f"\n[NETWORK ERROR] Attempt {attempt}/{max_attempts} failed: {e}"
                )
                if attempt >= max_attempts:
                    print(f"[NETWORK ERROR] Giving up on URL: {url}")
                    return None
                time.sleep(min(2 ** attempt, 30))
                continue

            if response.status_code == 200:
                try:
                    return response.json()
                except ValueError:
                    print(f"\n[INVALID JSON] URL: {url}")
                    print(f"Response: {response.text[:500]}")
                    return None
            elif response.status_code == 429:
                try:
                    retry_after = int(
                        float(response.headers.get("Retry-After", 10))
                    )
                except (TypeError, ValueError):
                    retry_after = 10
                print(
                    f"\n[!] 429 Rate Limit (attempt {attempt}/{max_attempts}). "
                    f"Sleeping {retry_after}s..."
                )
                if attempt >= max_attempts:
                    print(f"[RATE LIMIT] Giving up on URL: {url}")
                    return None
                time.sleep(retry_after)
            elif response.status_code == 404:
                return None
            elif response.status_code == 401:
                sys.exit(
                    "\n[ERROR 401] Invalid API Key syntax. Check your token!"
                )
            elif response.status_code == 403:
                sys.exit(
                    "\n[ERROR 403] API key expired! Refresh at developer.riotgames.com"
                )
            elif response.status_code >= 500:
                print(
                    f"\n[HTTP {response.status_code}] Server error "
                    f"(attempt {attempt}/{max_attempts}) URL: {url}"
                )
                print(f"Response: {response.text[:500]}")
                if attempt >= max_attempts:
                    return None
                time.sleep(min(2 ** attempt, 30))
            else:
                print(f"\n[HTTP {response.status_code}] URL: {url}")
                print(f"Response: {response.text}")
                return None

        return None


def get_cached_json(client: RiotApiClient, url: str, cache_path: Path) -> dict:
    if cache_path.exists():
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass

    data = client.request(url)
    if data:
        try:
            write_json_atomic(cache_path, data)
        except Exception as e:
            print(f"[!] Could not cache JSON file {cache_path}: {e}")
    return data


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_cache_timestamp(value) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and value.strip():
        try:
            dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp()
    return None


def is_account_cache_entry_valid(
    entry,
    now: float | None = None,
    ttl_seconds: int = ACCOUNT_CACHE_TTL_SECONDS,
) -> bool:
    if not isinstance(entry, dict) or not entry.get("puuid"):
        return False
    region = str(entry.get("region") or "").strip().lower()
    if region not in MATCH_REGIONS:
        return False
    updated_at = parse_cache_timestamp(entry.get("updated_at"))
    if updated_at is None:
        return False
    now = time.time() if now is None else now
    age = now - updated_at
    return -60.0 <= age < ttl_seconds


def load_account_cache(cache_path: Path = ACCOUNT_CACHE_FILE) -> dict:
    if not cache_path.exists():
        return {}
    try:
        with open(cache_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_account_cache(
    cache: dict, cache_path: Path = ACCOUNT_CACHE_FILE
) -> None:
    try:
        write_json_atomic(cache_path, cache)
    except Exception as e:
        print(f"[!] Could not save account cache {cache_path}: {e}")


def account_cluster_priority(preferred_region: str | None = None) -> list[str]:
    if not preferred_region:
        return list(ACCOUNT_REGIONS)
    cluster = "asia" if preferred_region == "sea" else preferred_region
    if cluster not in ACCOUNT_REGIONS:
        return list(ACCOUNT_REGIONS)
    return [cluster] + [c for c in ACCOUNT_REGIONS if c != cluster]


def get_puuid_global(
    game_name: str,
    tag_line: str,
    client: RiotApiClient,
    preferred_region: str | None = None,
) -> str:
    clean_name = quote(game_name.strip())
    clean_tag = quote(tag_line.strip())

    for cluster in account_cluster_priority(preferred_region):
        url = f"https://{cluster}.api.riotgames.com/riot/account/v1/accounts/by-riot-id/{clean_name}/{clean_tag}"
        data = client.request(url)
        if data and "puuid" in data:
            return data["puuid"]

    sys.exit(
        f"\n[ERROR] Account '{game_name}#{tag_line}' not found in any Riot cluster."
    )


def resolve_account_identity(
    game_name: str,
    tag_line: str,
    client: RiotApiClient,
    region_override: str | None = None,
    cache_path: Path = ACCOUNT_CACHE_FILE,
    now: float | None = None,
) -> tuple[str, str]:
    """Resolve puuid + match region, using a 24h local cache when possible."""
    region_override = (region_override or "").strip().lower() or None
    if region_override and region_override not in MATCH_REGIONS:
        raise ValueError(
            f"Unsupported region '{region_override}'. "
            f"Allowed values: {', '.join(MATCH_REGIONS)}."
        )

    cache_key = f"{game_name.strip()}#{tag_line.strip()}".lower()
    cache = load_account_cache(cache_path)
    entry = cache.get(cache_key)
    if is_account_cache_entry_valid(entry, now=now):
        cached_region = str(entry["region"]).strip().lower()
        region = region_override or cached_region
        print(
            f"[CACHE] Account {game_name}#{tag_line} resolved from cache "
            f"(region: {region.upper()})."
        )
        if region != cached_region:
            cache[cache_key] = {
                **entry,
                "region": region,
                "updated_at": utc_now_iso(),
            }
            save_account_cache(cache, cache_path)
        return entry["puuid"], region

    puuid = get_puuid_global(
        game_name, tag_line, client, preferred_region=region_override
    )
    region = region_override or detect_match_region(puuid, tag_line, client)
    cache[cache_key] = {
        "puuid": puuid,
        "region": region,
        "updated_at": utc_now_iso(),
    }
    save_account_cache(cache, cache_path)
    return puuid, region


def detect_match_region(
    puuid: str, tag_line: str, client: RiotApiClient
) -> str:
    print("Checking active match regions...")
    tag_upper = tag_line.upper().strip()
    if any(k in tag_upper for k in ["EUW", "EUN", "RU", "TR"]):
        priority = ["europe", "americas", "asia", "sea"]
    elif any(k in tag_upper for k in ["NA", "BR", "LAS", "LAN"]):
        priority = ["americas", "europe", "asia", "sea"]
    elif any(k in tag_upper for k in ["KR", "JP"]):
        priority = ["asia", "sea", "europe", "americas"]
    elif any(k in tag_upper for k in ["OCE", "SG", "VN", "TW"]):
        priority = ["sea", "asia", "europe", "americas"]
    else:
        priority = MATCH_REGIONS

    for reg in priority:
        test_url = f"https://{reg}.api.riotgames.com/lol/match/v5/matches/by-puuid/{puuid}/ids?start=0&count=1"
        res = client.request(test_url)
        if res and len(res) > 0:
            print(f"[+] Active match region: {reg.upper()}")
            return reg

    print("[!] No recent matches found. Defaulting to 'europe'.")
    return "europe"


def iter_match_ids(
    client: RiotApiClient,
    region_route: str,
    puuid: str,
    type_param: str = "",
    batch_size: int = MAX_MATCH_IDS_BATCH,
    time_param: str = "",
):
    """Yield match IDs lazily, fetching at most 100 per request."""
    batch_size = max(1, min(MAX_MATCH_IDS_BATCH, batch_size))
    start = 0

    while True:
        url = (
            f"https://{region_route}.api.riotgames.com/lol/match/v5/matches/"
            f"by-puuid/{puuid}/ids?start={start}&count={batch_size}"
            f"{type_param}{time_param}"
        )
        batch = client.request(url)
        if not batch:
            break

        yield from batch

        if len(batch) < batch_size:
            break
        start += len(batch)


def iter_match_ids_with_fallback(
    client: RiotApiClient,
    region_route: str,
    puuid: str,
    type_param: str = "",
    time_param: str = "",
    allow_unfiltered_fallback: bool = False,
):
    """Yield IDs with the server filter.

    An empty filtered result for a date range is normal when no games of that
    queue were played. The unfiltered retry is therefore opt-in only
    (``--allow-unfiltered-fallback``) to avoid downloading and discarding
    unrelated queues.
    """
    if type_param:
        produced = 0
        for match_id in iter_match_ids(
            client, region_route, puuid, type_param, time_param=time_param
        ):
            produced += 1
            yield match_id

        if produced == 0:
            if allow_unfiltered_fallback:
                print(
                    f"[!] Empty result with '{type_param}', retrying without "
                    "server filter (--allow-unfiltered-fallback)..."
                )
                yield from iter_match_ids(
                    client, region_route, puuid, "", time_param=time_param
                )
            else:
                print(
                    f"[INFO] No matches with '{type_param}' in the selected "
                    "range. Unfiltered fallback is disabled by default."
                )
    else:
        yield from iter_match_ids(
            client, region_route, puuid, "", time_param=time_param
        )


def format_duration(seconds: int | float | None) -> str | None:
    if seconds is None:
        return None
    s = int(seconds)
    return f"{s // 60:02d}:{s % 60:02d}"


def resolve_output_filename(
    base_name: str,
    output_dir: Path = OUTPUT_DIR,
    force_timestamp: bool = False,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    clean_name = base_name.replace(".csv", "").replace(".xlsx", "").strip()
    csv_path = output_dir / f"{clean_name}.csv"
    xlsx_path = output_dir / f"{clean_name}.xlsx"

    if force_timestamp or csv_path.exists() or xlsx_path.exists():
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return output_dir / f"{clean_name}_{timestamp}"
    return output_dir / clean_name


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


def _default_timeline_stats(game_duration_sec: int) -> dict:
    return {
        # Срезы 15m
        "kills_at_15": 0,
        "deaths_at_15": 0,
        "assists_at_15": 0,
        "opp_kills_at_15": None,
        "opp_deaths_at_15": None,
        "opp_assists_at_15": None,
        "opp_kills_on_me_at_15": None,
        "opp_kills_on_teammates_at_15": None,
        "gold_diff_at_15": None,
        "cs_diff_at_15": None,
        "level_diff_at_15": None,
        "team_kills_at_15": 0,
        "team_deaths_at_15": 0,
        "team_gold_diff_at_15": None,
        "top_gold_diff_at_15": None,
        "jungle_gold_diff_at_15": None,
        "mid_gold_diff_at_15": None,
        "bottom_gold_diff_at_15": None,
        "support_gold_diff_at_15": None,
        # Срезы 31m
        "reached_31m": game_duration_sec >= 1860,
        "kills_at_31": None,
        "deaths_at_31": None,
        "assists_at_31": None,
        "cs_at_31": None,
        "gold_at_31": None,
        "level_at_31": None,
        "opp_kills_at_31": None,
        "opp_deaths_at_31": None,
        "opp_assists_at_31": None,
        "opp_kills_on_me_at_31": None,
        "opp_kills_on_teammates_at_31": None,
        "gold_diff_at_31": None,
        "cs_diff_at_31": None,
        "level_diff_at_31": None,
        "team_kills_at_31": None,
        "team_deaths_at_31": None,
        "team_gold_diff_at_31": None,
        "top_gold_diff_at_31": None,
        "jungle_gold_diff_at_31": None,
        "mid_gold_diff_at_31": None,
        "bottom_gold_diff_at_31": None,
        "support_gold_diff_at_31": None,
        "dragons_team_at_31": None,
        "dragons_enemy_at_31": None,
        "barons_team_at_31": None,
        "barons_enemy_at_31": None,
        "heralds_team_at_31": None,
        "heralds_enemy_at_31": None,
        "voidgrubs_team_at_31": None,
        "voidgrubs_enemy_at_31": None,
        "towers_team_at_31": None,
        "towers_enemy_at_31": None,
        "inhibs_team_at_31": None,
        "inhibs_enemy_at_31": None,
        # Метрики смертей и ошибок
        "solo_deaths": 0,
        "isolated_deaths": 0,
        "first_death_timestamp": None,
        "first_death_seconds": None,
        "deaths_before_objective_60s": 0,
        "deaths_by_enemy_jungler_at_15": 0,
        "first_blood_victim": False,
        "bounties_collected": 0,
        "bounties_given": 0,
        "gold_unspent_at_death_avg": 0,
        # Командные баунти (киллы)
        "team_kill_bounties_total": 0,
        "teammates_bounties_total": 0,
        "teammates_bounties_with_me": 0,
        "teammates_bounties_without_me": 0,
        "team_bounties_with_me": 0,
        "team_bounties_without_me": 0,
        "team_bounties_presence_pct": None,
        "team_kill_bounties_count": 0,
        "teammates_bounties_with_me_count": 0,
        "teammates_bounties_without_me_count": 0,
        # Командные баунти (объекты)
        "team_objective_bounties_total": 0,
        "team_bounties_total": 0,
        # Темп и спайки
        "level_6_timestamp": None,
        "level_6_seconds": None,
        "item_1_completed_timestamp": None,
        "item_2_completed_timestamp": None,
        "item_1_time_diff_vs_opp": None,
        "item_1_time_diff_vs_opp_sec": None,
    }


class FrameLookup:
    """Fast timestamp-based lookup over timeline frames."""

    def __init__(self, frames: list[dict]):
        indexed = sorted(
            enumerate(frames),
            key=lambda pair: (pair[1].get("timestamp", 0) or 0, pair[0]),
        )
        self.frames = [frame for _, frame in indexed]
        self.timestamps = [
            int(frame.get("timestamp", 0) or 0) for frame in self.frames
        ]

    def nearest(
        self,
        target_ts: int,
        tolerance_ms: int | None = FRAME_MATCH_TOLERANCE_MS,
    ) -> dict | None:
        if not self.frames:
            return None
        idx = bisect.bisect_left(self.timestamps, target_ts)
        candidates = []
        if idx < len(self.frames):
            candidates.append(idx)
        if idx > 0:
            candidates.append(idx - 1)
        best = min(
            candidates, key=lambda i: abs(self.timestamps[i] - target_ts)
        )
        if (
            tolerance_ms is not None
            and abs(self.timestamps[best] - target_ts) > tolerance_ms
        ):
            return None
        return self.frames[best]

    def at_or_before(self, target_ts: int) -> dict | None:
        if not self.frames:
            return None
        idx = bisect.bisect_right(self.timestamps, target_ts) - 1
        if idx < 0:
            return None
        return self.frames[idx]


def _resolve_monster_killer_team(
    event: dict,
    my_team_id: int,
    enemy_team_id: int,
    my_team_pids: set[int],
) -> int | None:
    killer_team = event.get("killerTeamId")
    if not killer_team:
        killer_id = event.get("killerId")
        if killer_id:
            killer_team = (
                my_team_id if killer_id in my_team_pids else enemy_team_id
            )
    return killer_team


def extract_champion_kill_records(events: list[dict]) -> list[dict]:
    records = []
    for event in events:
        if event.get("type") != "CHAMPION_KILL":
            continue
        records.append(
            {
                "timestamp": event.get("timestamp", 0) or 0,
                "killerId": event.get("killerId"),
                "victimId": event.get("victimId"),
                "assistingParticipantIds": list(
                    event.get("assistingParticipantIds") or []
                ),
                "position": event.get("position"),
                "shutdownBounty": event.get("shutdownBounty", 0) or 0,
            }
        )
    return records


def _positions_within_range(
    pos_a: dict | None, pos_b: dict | None, max_distance: float = 3000.0
) -> bool:
    if not pos_a or not pos_b:
        return True
    ax, ay = pos_a.get("x"), pos_a.get("y")
    bx, by = pos_b.get("x"), pos_b.get("y")
    if ax is None or ay is None or bx is None or by is None:
        return True
    return math.hypot(ax - bx, ay - by) <= max_distance


def is_player_present_in_fight(
    target_kill: dict,
    all_kills: list[dict],
    my_pid: int,
    time_window_ms: int = 15_000,
    max_distance: float = 3000.0,
) -> bool:
    """Check whether my_pid participated in the fight around a teammate kill."""
    if my_pid in (target_kill.get("assistingParticipantIds") or []):
        return True

    kill_ts = target_kill.get("timestamp", 0) or 0
    kill_pos = target_kill.get("position")
    for candidate in all_kills:
        if candidate is target_kill:
            continue
        candidate_ts = candidate.get("timestamp", 0) or 0
        if abs(candidate_ts - kill_ts) > time_window_ms:
            continue
        involved = (
            candidate.get("killerId") == my_pid
            or my_pid in (candidate.get("assistingParticipantIds") or [])
            or candidate.get("victimId") == my_pid
        )
        if not involved:
            continue
        if not _positions_within_range(
            kill_pos, candidate.get("position"), max_distance
        ):
            continue
        return True
    return False


def compute_kill_bounty_stats(
    kills: list[dict],
    my_pid: int,
    my_team_pids: set[int],
) -> dict:
    stats = {
        "bounties_collected": 0,
        "team_kill_bounties_total": 0,
        "teammates_bounties_total": 0,
        "teammates_bounties_with_me": 0,
        "teammates_bounties_without_me": 0,
        "team_bounties_with_me": 0,
        "team_bounties_without_me": 0,
        "team_bounties_presence_pct": None,
        "team_kill_bounties_count": 0,
        "teammates_bounties_with_me_count": 0,
        "teammates_bounties_without_me_count": 0,
    }

    for kill in kills:
        shutdown = kill.get("shutdownBounty", 0) or 0
        killer = kill.get("killerId")

        if killer == my_pid:
            stats["bounties_collected"] += shutdown

        if killer not in my_team_pids:
            continue

        stats["team_kill_bounties_total"] += shutdown
        if shutdown > 0:
            stats["team_kill_bounties_count"] += 1

        if killer != my_pid and shutdown > 0:
            if is_player_present_in_fight(kill, kills, my_pid):
                stats["teammates_bounties_with_me"] += shutdown
                stats["teammates_bounties_with_me_count"] += 1
            else:
                stats["teammates_bounties_without_me_count"] += 1

    stats["teammates_bounties_total"] = (
        stats["team_kill_bounties_total"] - stats["bounties_collected"]
    )
    stats["teammates_bounties_without_me"] = (
        stats["teammates_bounties_total"]
        - stats["teammates_bounties_with_me"]
    )
    stats["team_bounties_with_me"] = (
        stats["bounties_collected"] + stats["teammates_bounties_with_me"]
    )
    stats["team_bounties_without_me"] = stats["teammates_bounties_without_me"]
    total = stats["team_kill_bounties_total"]
    stats["team_bounties_presence_pct"] = (
        round((stats["team_bounties_with_me"] / total) * 100, 2)
        if total > 0
        else None
    )
    return stats


def compute_objective_bounty_total(
    events: list[dict],
    my_team_id: int,
    my_team_pids: set[int],
) -> int:
    total = 0
    for event in events:
        etype = event.get("type")
        if etype == "BUILDING_KILL":
            # teamId is the owner of the destroyed building.
            owner_team = event.get("teamId")
            if owner_team in (100, 200) and owner_team != my_team_id:
                total += event.get("bounty", 0) or 0
        elif etype == "ELITE_MONSTER_KILL":
            killer_team = event.get("killerTeamId")
            if not killer_team:
                killer_id = event.get("killerId")
                killer_team = (
                    my_team_id if killer_id in my_team_pids else None
                )
            if killer_team == my_team_id:
                total += event.get("bounty", 0) or 0
    return total


def apply_frame_snapshot(
    data: dict,
    suffix: str,
    frame: dict,
    my_pid: int,
    opp_pid: int | None,
    my_team_pids: set[int],
    enemy_team_pids: set[int],
    role_to_pids: dict,
) -> None:
    pf = frame.get("participantFrames", {}) if frame else {}
    if not pf:
        return

    my_team_gold = sum(
        pf.get(str(pid), {}).get("totalGold", 0) for pid in my_team_pids
    )
    opp_team_gold = sum(
        pf.get(str(pid), {}).get("totalGold", 0) for pid in enemy_team_pids
    )
    data[f"team_gold_diff_at_{suffix}"] = my_team_gold - opp_team_gold

    for role_key in ["TOP", "JUNGLE", "MID", "BOTTOM", "SUPPORT"]:
        pair = role_to_pids.get(role_key)
        if pair and pair.get("my") and pair.get("opp"):
            g_my = pf.get(str(pair["my"]), {}).get("totalGold", 0)
            g_opp = pf.get(str(pair["opp"]), {}).get("totalGold", 0)
            data[f"{role_key.lower()}_gold_diff_at_{suffix}"] = g_my - g_opp

    my_pf = pf.get(str(my_pid), {})
    if suffix == "31":
        data["gold_at_31"] = my_pf.get("totalGold", 0)
        data["cs_at_31"] = my_pf.get("minionsKilled", 0) + my_pf.get(
            "jungleMinionsKilled", 0
        )
        data["level_at_31"] = my_pf.get("level", 1)

    if opp_pid:
        opp_pf = pf.get(str(opp_pid), {})
        my_gold = my_pf.get("totalGold", 0)
        opp_gold = opp_pf.get("totalGold", 0)
        data[f"gold_diff_at_{suffix}"] = my_gold - opp_gold

        cs_my = my_pf.get("minionsKilled", 0) + my_pf.get(
            "jungleMinionsKilled", 0
        )
        cs_opp = opp_pf.get("minionsKilled", 0) + opp_pf.get(
            "jungleMinionsKilled", 0
        )
        data[f"cs_diff_at_{suffix}"] = cs_my - cs_opp
        data[f"level_diff_at_{suffix}"] = my_pf.get(
            "level", 1
        ) - opp_pf.get("level", 1)


def parse_timeline_extended(
    timeline_data: dict,
    my_pid: int,
    opp_pid: int | None,
    enemy_jg_pid: int | None,
    my_team_pids: set[int],
    enemy_team_pids: set[int],
    role_to_pids: dict,
    game_duration_sec: int,
    item_prices: dict,
    my_team_id: int = 100,
) -> dict:
    data = _default_timeline_stats(game_duration_sec)
    if not timeline_data or "info" not in timeline_data:
        return data

    frames = timeline_data["info"].get("frames", [])
    if not frames:
        data["reached_31m"] = False
        return data

    ts_15 = 15 * 60 * 1000
    ts_31 = 31 * 60 * 1000

    lookup = FrameLookup(frames)
    frame_15 = lookup.nearest(ts_15)
    if frame_15 is None:
        frame_15 = lookup.at_or_before(ts_15) or frames[0]
    frame_31 = lookup.nearest(ts_31)
    data["reached_31m"] = bool(game_duration_sec >= 1860 and frame_31 is not None)

    events = [
        event
        for frame in frames
        for event in (frame.get("events") or [])
    ]

    kill_records = extract_champion_kill_records(events)
    data.update(compute_kill_bounty_stats(kill_records, my_pid, my_team_pids))
    data["team_objective_bounties_total"] = compute_objective_bounty_total(
        events, my_team_id, my_team_pids
    )
    data["team_bounties_total"] = (
        data["team_kill_bounties_total"]
        + data["team_objective_bounties_total"]
    )

    enemy_team_id = 200 if my_team_id == 100 else 100

    my_k15 = my_d15 = my_a15 = 0
    opp_k15 = opp_d15 = opp_a15 = 0
    opp_on_me15 = opp_on_team15 = 0
    team_k15 = team_d15 = 0

    my_k31 = my_d31 = my_a31 = 0
    opp_k31 = opp_d31 = opp_a31 = 0
    opp_on_me31 = opp_on_team31 = 0
    team_k31 = team_d31 = 0

    dragons_my31 = dragons_opp31 = 0
    barons_my31 = barons_opp31 = 0
    heralds_my31 = heralds_opp31 = 0
    grubs_my31 = grubs_opp31 = 0
    towers_my31 = towers_opp31 = 0
    inhibs_my31 = inhibs_opp31 = 0

    first_blood_seen = False
    my_unspent_golds = []

    # (timestamp, killer_team_id) for deaths_before_objective_60s
    epic_monster_events = []
    epic_monster_types = {
        "DRAGON",
        "BARON_NASHOR",
        "RIFT_HERALD",
        "HORDE",
        "ATAKHAN",
    }
    for event in events:
        if (
            event.get("type") == "ELITE_MONSTER_KILL"
            and event.get("monsterType") in epic_monster_types
        ):
            epic_monster_events.append(
                (
                    event.get("timestamp", 0) or 0,
                    _resolve_monster_killer_team(
                        event, my_team_id, enemy_team_id, my_team_pids
                    ),
                )
            )

    # (timestamp, item_id) for completed items
    my_completed_items = []
    opp_completed_items = []

    def remove_completed_item(items: list, item_id: int):
        """ITEM_UNDO: drop the latest purchase of this item, if tracked."""
        for idx in range(len(items) - 1, -1, -1):
            if items[idx][1] == item_id:
                del items[idx]
                return
        if items:
            items.pop()

    for event in events:
        ets = event.get("timestamp", 0) or 0
        etype = event.get("type")

        # Взятие 6-го уровня
        if (
            etype == "LEVEL_UP"
            and event.get("participantId") == my_pid
            and event.get("level") == 6
        ):
            if data["level_6_seconds"] is None:
                data["level_6_seconds"] = int(ets / 1000)
                data["level_6_timestamp"] = format_duration(
                    data["level_6_seconds"]
                )

        # Спайки предметов игрока и оппонента
        if etype == "ITEM_PURCHASED":
            pid = event.get("participantId")
            item_id = event.get("itemId", 0)
            if item_prices.get(item_id, {}).get("is_completed", False):
                if pid == my_pid:
                    my_completed_items.append((ets, item_id))
                elif opp_pid and pid == opp_pid:
                    opp_completed_items.append((ets, item_id))

        # Отмена покупки (Riot refund): убираем ошибочный спайк
        if etype == "ITEM_UNDO":
            pid = event.get("participantId")
            before_id = event.get("beforeId", 0)
            if item_prices.get(before_id, {}).get("is_completed", False):
                if pid == my_pid:
                    remove_completed_item(my_completed_items, before_id)
                elif opp_pid and pid == opp_pid:
                    remove_completed_item(opp_completed_items, before_id)

        # Убийства и смерти
        if etype == "CHAMPION_KILL":
            killer = event.get("killerId")
            victim = event.get("victimId")
            assists = event.get("assistingParticipantIds", []) or []
            # 'bounty' is base kill gold; real streak shutdowns are here.
            shutdown_bounty = event.get("shutdownBounty", 0) or 0

            # Первая кровь на карте
            if not first_blood_seen:
                first_blood_seen = True
                if victim == my_pid:
                    data["first_blood_victim"] = True

            # Анализ смертей игрока
            if victim == my_pid:
                if data["first_death_seconds"] is None:
                    data["first_death_seconds"] = int(ets / 1000)
                    data["first_death_timestamp"] = format_duration(
                        data["first_death_seconds"]
                    )

                if len(assists) == 0:
                    data["solo_deaths"] += 1

                data["bounties_given"] += shutdown_bounty

                # Неизрасходованное золото при смерти: последний фрейм
                # строго до или в момент смерти (по реальному timestamp).
                death_frame = lookup.at_or_before(ets)
                if death_frame is not None:
                    gold_at_f = (
                        death_frame.get("participantFrames", {})
                        .get(str(my_pid), {})
                        .get("currentGold", 0)
                    )
                    my_unspent_golds.append(gold_at_f)

                # Смерть перед объектом за 60 секунд: объект должна
                # забрать именно вражеская команда.
                if any(
                    0 < (obj_t - ets) <= 60000
                    and obj_team is not None
                    and obj_team != my_team_id
                    for obj_t, obj_team in epic_monster_events
                ):
                    data["deaths_before_objective_60s"] += 1

                # Изолированная смерть (нет союзников ближе 2500 единиц)
                kill_pos = event.get("position")
                if kill_pos:
                    pos_frame = lookup.nearest(ets, tolerance_ms=None)
                    if pos_frame is not None:
                        f_curr = pos_frame.get("participantFrames", {})
                        teammate_dists = []
                        for t_pid in my_team_pids:
                            if t_pid != my_pid and str(t_pid) in f_curr:
                                t_pos = f_curr[str(t_pid)].get("position")
                                if t_pos:
                                    dist = (
                                        (
                                            kill_pos.get("x", 0)
                                            - t_pos.get("x", 0)
                                        )
                                        ** 2
                                        + (
                                            kill_pos.get("y", 0)
                                            - t_pos.get("y", 0)
                                        )
                                        ** 2
                                    ) ** 0.5
                                    teammate_dists.append(dist)
                        if teammate_dists and min(teammate_dists) > 2500:
                            data["isolated_deaths"] += 1

            # Ганк вражеского лесника до 15:00
            if ets <= ts_15 and victim == my_pid and enemy_jg_pid:
                if killer == enemy_jg_pid or enemy_jg_pid in assists:
                    data["deaths_by_enemy_jungler_at_15"] += 1

            # Срез 15м
            if ets <= ts_15:
                if killer == my_pid:
                    my_k15 += 1
                if victim == my_pid:
                    my_d15 += 1
                if my_pid in assists:
                    my_a15 += 1

                if killer in my_team_pids:
                    team_k15 += 1
                if victim in my_team_pids:
                    team_d15 += 1

                if opp_pid:
                    if killer == opp_pid:
                        opp_k15 += 1
                        if victim == my_pid:
                            opp_on_me15 += 1
                        elif victim in my_team_pids:
                            opp_on_team15 += 1
                    if victim == opp_pid:
                        opp_d15 += 1
                    if opp_pid in assists:
                        opp_a15 += 1

            # Срез 31м
            if ets <= ts_31:
                if killer == my_pid:
                    my_k31 += 1
                if victim == my_pid:
                    my_d31 += 1
                if my_pid in assists:
                    my_a31 += 1

                if killer in my_team_pids:
                    team_k31 += 1
                if victim in my_team_pids:
                    team_d31 += 1

                if opp_pid:
                    if killer == opp_pid:
                        opp_k31 += 1
                        if victim == my_pid:
                            opp_on_me31 += 1
                        elif victim in my_team_pids:
                            opp_on_team31 += 1
                    if victim == opp_pid:
                        opp_d31 += 1
                    if opp_pid in assists:
                        opp_a31 += 1

        elif ets <= ts_31 and etype == "ELITE_MONSTER_KILL":
            mtype = event.get("monsterType")
            msubtype = event.get("monsterSubType", "")
            killer_team = _resolve_monster_killer_team(
                event, my_team_id, enemy_team_id, my_team_pids
            )

            is_my = killer_team == my_team_id
            if mtype == "DRAGON":
                dragons_my31 += 1 if is_my else 0
                dragons_opp31 += 0 if is_my else 1
            elif mtype == "BARON_NASHOR":
                barons_my31 += 1 if is_my else 0
                barons_opp31 += 0 if is_my else 1
            elif mtype == "RIFT_HERALD":
                heralds_my31 += 1 if is_my else 0
                heralds_opp31 += 0 if is_my else 1
            elif mtype == "HORDE" or "HORDE" in msubtype:
                grubs_my31 += 1 if is_my else 0
                grubs_opp31 += 0 if is_my else 1

        elif ets <= ts_31 and etype == "BUILDING_KILL":
            btype = event.get("buildingType")
            bteam = event.get("teamId")
            # teamId is the owner of the destroyed building.
            is_my = bteam == my_team_id
            if btype == "TOWER_BUILDING":
                towers_opp31 += 1 if is_my else 0
                towers_my31 += 0 if is_my else 1
            elif btype == "INHIBITOR_BUILDING":
                inhibs_opp31 += 1 if is_my else 0
                inhibs_my31 += 0 if is_my else 1

    # Запись спайков и сравнение с оппонентом
    if len(my_completed_items) > 0:
        data["item_1_completed_timestamp"] = format_duration(
            my_completed_items[0][0] // 1000
        )
    if len(my_completed_items) > 1:
        data["item_2_completed_timestamp"] = format_duration(
            my_completed_items[1][0] // 1000
        )

    if len(my_completed_items) > 0 and len(opp_completed_items) > 0:
        diff_sec = int(
            (my_completed_items[0][0] - opp_completed_items[0][0]) / 1000
        )
        data["item_1_time_diff_vs_opp_sec"] = diff_sec
        data["item_1_time_diff_vs_opp"] = f"{diff_sec:+d}s"

    if my_unspent_golds:
        data["gold_unspent_at_death_avg"] = int(
            sum(my_unspent_golds) / len(my_unspent_golds)
        )

    data["kills_at_15"] = my_k15
    data["deaths_at_15"] = my_d15
    data["assists_at_15"] = my_a15
    data["team_kills_at_15"] = team_k15
    data["team_deaths_at_15"] = team_d15

    pf15 = frame_15.get("participantFrames", {})
    if pf15:
        if opp_pid:
            data["opp_kills_at_15"] = opp_k15
            data["opp_deaths_at_15"] = opp_d15
            data["opp_assists_at_15"] = opp_a15
            data["opp_kills_on_me_at_15"] = opp_on_me15
            data["opp_kills_on_teammates_at_15"] = opp_on_team15
        apply_frame_snapshot(
            data,
            "15",
            frame_15,
            my_pid,
            opp_pid,
            my_team_pids,
            enemy_team_pids,
            role_to_pids,
        )

    if data["reached_31m"] and frame_31:
        data["kills_at_31"] = my_k31
        data["deaths_at_31"] = my_d31
        data["assists_at_31"] = my_a31
        data["team_kills_at_31"] = team_k31
        data["team_deaths_at_31"] = team_d31
        data["dragons_team_at_31"] = dragons_my31
        data["dragons_enemy_at_31"] = dragons_opp31
        data["barons_team_at_31"] = barons_my31
        data["barons_enemy_at_31"] = barons_opp31
        data["heralds_team_at_31"] = heralds_my31
        data["heralds_enemy_at_31"] = heralds_opp31
        data["voidgrubs_team_at_31"] = grubs_my31
        data["voidgrubs_enemy_at_31"] = grubs_opp31
        data["towers_team_at_31"] = towers_my31
        data["towers_enemy_at_31"] = towers_opp31
        data["inhibs_team_at_31"] = inhibs_my31
        data["inhibs_enemy_at_31"] = inhibs_opp31

        pf31 = frame_31.get("participantFrames", {})
        if pf31:
            if opp_pid:
                data["opp_kills_at_31"] = opp_k31
                data["opp_deaths_at_31"] = opp_d31
                data["opp_assists_at_31"] = opp_a31
                data["opp_kills_on_me_at_31"] = opp_on_me31
                data["opp_kills_on_teammates_at_31"] = opp_on_team31
            apply_frame_snapshot(
                data,
                "31",
                frame_31,
                my_pid,
                opp_pid,
                my_team_pids,
                enemy_team_pids,
                role_to_pids,
            )

    return data


def calculate_tilt_metrics(rows: list[dict]) -> list[dict]:
    if not rows:
        return rows

    rows_sorted = sorted(rows, key=lambda x: x["game_start_timestamp"])
    current_session_num = 1
    last_game_end_ts = None

    for i, row in enumerate(rows_sorted):
        start_ts = row["game_start_timestamp"]
        duration_ms = row["duration_seconds"] * 1000
        end_ts = start_ts + duration_ms

        if last_game_end_ts is None:
            row["game_number_in_session"] = 1
            row["minutes_since_last_game"] = None
        else:
            diff_minutes = round((start_ts - last_game_end_ts) / (1000 * 60), 1)
            if diff_minutes > 150:
                current_session_num = 1
                row["minutes_since_last_game"] = None
            else:
                current_session_num += 1
                row["minutes_since_last_game"] = max(0.0, diff_minutes)

            row["game_number_in_session"] = current_session_num

        last_game_end_ts = end_ts

    return sorted(
        rows_sorted, key=lambda x: x["game_start_timestamp"], reverse=True
    )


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
    # Priority: CLI --queue > params.txt queue > "ranked".
    # The dashboard passes --queue explicitly for date-range runs, so using
    # the params.txt value here does not change dashboard behaviour.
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


def resolve_duration_seconds(info: dict) -> int:
    raw_duration = info.get("gameDuration", 0) or 0
    return raw_duration // 1000 if raw_duration > 15000 else raw_duration


def build_role_to_pids(
    participants: list[dict], my_team_id: int, is_sr: bool
) -> dict:
    role_to_pids = {}
    if not is_sr:
        return role_to_pids
    role_to_pids = {
        role: {"my": None, "opp": None}
        for role in ["TOP", "JUNGLE", "MID", "BOTTOM", "SUPPORT"]
    }
    for participant in participants:
        p_pos = ROLE_MAP.get(
            participant.get("teamPosition")
            or participant.get("individualPosition")
            or "",
            "",
        )
        if p_pos in role_to_pids:
            side = (
                "my"
                if participant["teamId"] == my_team_id
                else "opp"
            )
            role_to_pids[p_pos][side] = participant["participantId"]
    return role_to_pids


def extract_primary_perk_id(me: dict):
    styles = (me.get("perks") or {}).get("styles") or []
    if not styles:
        return None
    selections = styles[0].get("selections") or []
    if not selections:
        return None
    return selections[0].get("perk")


def build_match_row(
    match_id: str,
    match_data: dict,
    timeline_data: dict | None,
    my_puuid: str,
    item_prices: dict,
    runes_map: dict,
) -> dict | None:
    """Build one flat export row from Match-v5 + Timeline-v5 payloads."""
    if not match_data or "info" not in match_data:
        return None

    info = match_data["info"]
    participants = info.get("participants", [])
    me = next(
        (p for p in participants if p.get("puuid") == my_puuid), None
    )
    if not me:
        return None

    qid = info.get("queueId", 0)
    start_ts = info.get(
        "gameStartTimestamp", info.get("gameCreation", 0)
    )
    duration_sec = resolve_duration_seconds(info)
    duration_min = max(0.1, duration_sec / 60)

    my_team_id = me["teamId"]
    my_team_players = [
        p for p in participants if p["teamId"] == my_team_id
    ]
    enemy_team_players = [
        p for p in participants if p["teamId"] != my_team_id
    ]

    my_team_pids = {p["participantId"] for p in my_team_players}
    enemy_team_pids = {p["participantId"] for p in enemy_team_players}
    my_pid = me["participantId"]

    enemy_jungler = next(
        (
            p
            for p in enemy_team_players
            if (p.get("teamPosition") or p.get("individualPosition"))
            == "JUNGLE"
        ),
        None,
    )
    enemy_jg_pid = enemy_jungler["participantId"] if enemy_jungler else None

    team_total_kills = sum(p["kills"] for p in my_team_players)
    team_total_damage = sum(
        p.get("totalDamageDealtToChampions", 0) for p in my_team_players
    )
    team_total_damage_taken = sum(
        p.get("totalDamageTaken", 0) for p in my_team_players
    )
    team_total_gold = sum(p.get("goldEarned", 0) for p in my_team_players)

    my_damage = me.get("totalDamageDealtToChampions", 0)
    my_dmg_taken = me.get("totalDamageTaken", 0)
    my_gold = me.get("goldEarned", 0)
    my_cs = me.get("totalMinionsKilled", 0) + me.get(
        "neutralMinionsKilled", 0
    )

    raw_pos = me.get("teamPosition") or me.get("individualPosition") or ""
    clean_role = ROLE_MAP.get(raw_pos, "UNKNOWN")
    is_sr = qid in SR_ALL_QUEUES

    role_to_pids = build_role_to_pids(participants, my_team_id, is_sr)
    opp_pid = (
        role_to_pids.get(clean_role, {}).get("opp") if is_sr else None
    )
    opponent = (
        next(
            (
                p
                for p in enemy_team_players
                if p.get("participantId") == opp_pid
            ),
            None,
        )
        if opp_pid
        else None
    )
    if opponent is None:
        opp_pid = None

    t_stats = parse_timeline_extended(
        timeline_data or {},
        my_pid,
        opp_pid,
        enemy_jg_pid,
        my_team_pids,
        enemy_team_pids,
        role_to_pids,
        duration_sec,
        item_prices,
        my_team_id=my_team_id,
    )

    primary_perk_id = extract_primary_perk_id(me)
    primary_rune_name = runes_map.get(
        primary_perk_id, str(primary_perk_id)
    )

    date_utc = datetime.fromtimestamp(
        start_ts / 1000, tz=timezone.utc
    ).strftime("%Y-%m-%d %H:%M")
    date_local = (
        datetime.fromtimestamp(start_ts / 1000, tz=timezone.utc)
        .astimezone()
        .strftime("%Y-%m-%d %H:%M")
    )
    patch_version = ".".join(info.get("gameVersion", "").split(".")[:2])

    s1 = SPELL_MAP.get(
        me.get("summoner1Id", 0), str(me.get("summoner1Id", 0))
    )
    s2 = SPELL_MAP.get(
        me.get("summoner2Id", 0), str(me.get("summoner2Id", 0))
    )
    queue_name = QUEUE_NAMES.get(qid, f"Custom/Other ({qid})")

    return {
        "match_id": match_id,
        "match_date_utc": date_utc,
        "match_date_local": date_local,
        "game_start_timestamp": start_ts,
        "patch": patch_version,
        "queue_name": queue_name,
        "queue_id": qid,
        "game_mode": info.get("gameMode", "CLASSIC"),
        "side": "Blue" if my_team_id == 100 else "Red",
        "duration_formatted": format_duration(duration_sec),
        "duration_seconds": int(duration_sec),
        "win": bool(me["win"]),
        "champion": me["championName"],
        "position": clean_role,
        "primary_rune": primary_rune_name,
        "summoner_spell_1": s1,
        "summoner_spell_2": s2,
        "summoner_spells": f"{s1} + {s2}",
        # KDA
        "kills": int(me["kills"]),
        "deaths": int(me["deaths"]),
        "assists": int(me["assists"]),
        "kda": round(
            (me["kills"] + me["assists"]) / max(1, me["deaths"]), 2
        ),
        "kill_participation_pct": round(
            ((me["kills"] + me["assists"]) / max(1, team_total_kills)) * 100,
            2,
        ),
        # Смерти и критические ошибки
        "first_death_timestamp": t_stats["first_death_timestamp"],
        "first_death_seconds": t_stats["first_death_seconds"],
        "deaths_before_objective_60s": t_stats[
            "deaths_before_objective_60s"
        ],
        "isolated_deaths": t_stats["isolated_deaths"],
        "solo_deaths": t_stats["solo_deaths"],
        "solo_kills": int(me.get("challenges", {}).get("soloKills", 0)),
        "first_blood_kill": bool(me.get("firstBloodKill", False)),
        "first_blood_assist": bool(me.get("firstBloodAssist", False)),
        "first_blood_victim": t_stats["first_blood_victim"],
        "deaths_by_enemy_jungler_at_15": t_stats[
            "deaths_by_enemy_jungler_at_15"
        ],
        # Шатдауны и бэки
        "gold_unspent_at_death_avg": t_stats["gold_unspent_at_death_avg"],
        "bounties_collected": t_stats["bounties_collected"],
        "bounties_given": t_stats["bounties_given"],
        # Командные баунти (киллы)
        "team_kill_bounties_total": t_stats["team_kill_bounties_total"],
        "teammates_bounties_total": t_stats["teammates_bounties_total"],
        "teammates_bounties_with_me": t_stats["teammates_bounties_with_me"],
        "teammates_bounties_without_me": t_stats[
            "teammates_bounties_without_me"
        ],
        "team_bounties_with_me": t_stats["team_bounties_with_me"],
        "team_bounties_without_me": t_stats["team_bounties_without_me"],
        "team_bounties_presence_pct": t_stats["team_bounties_presence_pct"],
        "team_kill_bounties_count": t_stats["team_kill_bounties_count"],
        "teammates_bounties_with_me_count": t_stats[
            "teammates_bounties_with_me_count"
        ],
        "teammates_bounties_without_me_count": t_stats[
            "teammates_bounties_without_me_count"
        ],
        # Командные баунти (объекты)
        "team_objective_bounties_total": t_stats[
            "team_objective_bounties_total"
        ],
        "team_bounties_total": t_stats["team_bounties_total"],
        # Пластины и строения
        "turret_plates_taken": int(
            me.get("challenges", {}).get("turretPlatesTaken", 0)
        ),
        "opp_turret_plates_taken": int(
            opponent.get("challenges", {}).get("turretPlatesTaken", 0)
        )
        if opponent
        else None,
        "first_tower_kill": bool(me.get("firstTowerKill", False)),
        "first_tower_assist": bool(me.get("firstTowerAssist", False)),
        "damage_to_turrets": int(
            me.get(
                "damageDealtToBuildings",
                me.get("damageDealtToTurrets", 0),
            )
        ),
        # Эффективность выживания и урон
        "damage_to_champions": int(my_damage),
        "team_damage_pct": round(
            (my_damage / max(1, team_total_damage)) * 100, 2
        ),
        "damage_taken_pct": round(
            (my_dmg_taken / max(1, team_total_damage_taken)) * 100, 2
        ),
        "damage_self_mitigated": int(me.get("damageSelfMitigated", 0)),
        "total_cc_dealt_sec": int(me.get("totalTimeCCDealt", 0)),
        "time_ccing_others": int(me.get("timeCCingOthers", 0)),
        # Тайминги спайков
        "level_6_timestamp": t_stats["level_6_timestamp"],
        "level_6_seconds": t_stats["level_6_seconds"],
        "item_1_completed_timestamp": t_stats["item_1_completed_timestamp"],
        "item_2_completed_timestamp": t_stats["item_2_completed_timestamp"],
        "item_1_time_diff_vs_opp": t_stats["item_1_time_diff_vs_opp"],
        "item_1_time_diff_vs_opp_sec": t_stats[
            "item_1_time_diff_vs_opp_sec"
        ],
        # 8 предметов
        "item0": me.get("item0", 0),
        "item1": me.get("item1", 0),
        "item2": me.get("item2", 0),
        "item3": me.get("item3", 0),
        "item4": me.get("item4", 0),
        "item5": me.get("item5", 0),
        "item6": me.get("item6", 0),
        "item7": me.get("item7", 0),
        # Вижен
        "vision_score": int(me.get("visionScore", 0)),
        "control_wards_bought": int(
            me.get("visionWardsBoughtInGame", 0)
        ),
        "wards_cleared": int(me.get("wardsKilled", 0)),
        "wards_placed": int(me.get("wardsPlaced", 0)),
        # Экономика
        "gold_earned": int(my_gold),
        "team_gold_pct": round(
            (my_gold / max(1, team_total_gold)) * 100, 2
        ),
        "gpm": round(my_gold / duration_min, 1),
        "cs": int(my_cs),
        "cspm": round(my_cs / duration_min, 2),
        # Срез 15 минут
        "lane_opponent": opponent["championName"] if opponent else None,
        "kills_at_15": t_stats["kills_at_15"],
        "deaths_at_15": t_stats["deaths_at_15"],
        "assists_at_15": t_stats["assists_at_15"],
        "opp_kills_at_15": t_stats["opp_kills_at_15"],
        "opp_deaths_at_15": t_stats["opp_deaths_at_15"],
        "opp_assists_at_15": t_stats["opp_assists_at_15"],
        "opp_kills_on_me_at_15": t_stats["opp_kills_on_me_at_15"],
        "opp_kills_on_teammates_at_15": t_stats[
            "opp_kills_on_teammates_at_15"
        ],
        "gold_diff_at_15": t_stats["gold_diff_at_15"],
        "cs_diff_at_15": t_stats["cs_diff_at_15"],
        "level_diff_at_15": t_stats["level_diff_at_15"],
        "team_kills_at_15": t_stats["team_kills_at_15"],
        "team_deaths_at_15": t_stats["team_deaths_at_15"],
        "team_gold_diff_at_15": t_stats["team_gold_diff_at_15"],
        "top_gold_diff_at_15": t_stats["top_gold_diff_at_15"],
        "jungle_gold_diff_at_15": t_stats["jungle_gold_diff_at_15"],
        "mid_gold_diff_at_15": t_stats["mid_gold_diff_at_15"],
        "bottom_gold_diff_at_15": t_stats["bottom_gold_diff_at_15"],
        "support_gold_diff_at_15": t_stats["support_gold_diff_at_15"],
        # Срез 31 минута
        "reached_31m": t_stats["reached_31m"],
        "kills_at_31": t_stats["kills_at_31"],
        "deaths_at_31": t_stats["deaths_at_31"],
        "assists_at_31": t_stats["assists_at_31"],
        "opp_kills_at_31": t_stats["opp_kills_at_31"],
        "opp_deaths_at_31": t_stats["opp_deaths_at_31"],
        "opp_assists_at_31": t_stats["opp_assists_at_31"],
        "opp_kills_on_me_at_31": t_stats["opp_kills_on_me_at_31"],
        "opp_kills_on_teammates_at_31": t_stats[
            "opp_kills_on_teammates_at_31"
        ],
        "cs_at_31": t_stats["cs_at_31"],
        "gold_at_31": t_stats["gold_at_31"],
        "level_at_31": t_stats["level_at_31"],
        "gold_diff_at_31": t_stats["gold_diff_at_31"],
        "cs_diff_at_31": t_stats["cs_diff_at_31"],
        "level_diff_at_31": t_stats["level_diff_at_31"],
        "team_kills_at_31": t_stats["team_kills_at_31"],
        "team_deaths_at_31": t_stats["team_deaths_at_31"],
        "team_gold_diff_at_31": t_stats["team_gold_diff_at_31"],
        "top_gold_diff_at_31": t_stats["top_gold_diff_at_31"],
        "jungle_gold_diff_at_31": t_stats["jungle_gold_diff_at_31"],
        "mid_gold_diff_at_31": t_stats["mid_gold_diff_at_31"],
        "bottom_gold_diff_at_31": t_stats["bottom_gold_diff_at_31"],
        "support_gold_diff_at_31": t_stats["support_gold_diff_at_31"],
        "dragons_team_at_31": t_stats["dragons_team_at_31"],
        "dragons_enemy_at_31": t_stats["dragons_enemy_at_31"],
        "barons_team_at_31": t_stats["barons_team_at_31"],
        "barons_enemy_at_31": t_stats["barons_enemy_at_31"],
        "heralds_team_at_31": t_stats["heralds_team_at_31"],
        "heralds_enemy_at_31": t_stats["heralds_enemy_at_31"],
        "voidgrubs_team_at_31": t_stats["voidgrubs_team_at_31"],
        "voidgrubs_enemy_at_31": t_stats["voidgrubs_enemy_at_31"],
        "towers_team_at_31": t_stats["towers_team_at_31"],
        "towers_enemy_at_31": t_stats["towers_enemy_at_31"],
        "inhibs_team_at_31": t_stats["inhibs_team_at_31"],
        "inhibs_enemy_at_31": t_stats["inhibs_enemy_at_31"],
        # Составы
        "my_team": ", ".join(
            [p["championName"] for p in my_team_players]
        ),
        "enemy_team": ", ".join(
            [p["championName"] for p in enemy_team_players]
        ),
    }


def write_dataframe_csv_atomic(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(
        f"{path.name}.tmp.{os.getpid()}.{time.time_ns()}"
    )
    try:
        df.to_csv(tmp_path, index=False, encoding="utf-8")
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass


def make_backup_path(
    final_filename: Path, backup_dir: Path = BACKUP_DIR
) -> Path:
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return (
        backup_dir
        / f"temp_backup_{final_filename.name}_{stamp}_{os.getpid()}.csv"
    )


def remove_file_if_exists(path: Path) -> None:
    try:
        if path.exists():
            path.unlink()
    except OSError:
        pass


def save_match_export(
    rows: list[dict], filename_base: Path
) -> tuple[Path, Path, bool]:
    final_rows = calculate_tilt_metrics(rows)
    df = pd.DataFrame(final_rows)
    csv_output = filename_base.with_suffix(".csv")
    excel_output = filename_base.with_suffix(".xlsx")

    write_dataframe_csv_atomic(df, csv_output)
    excel_saved = False
    try:
        df.to_excel(excel_output, index=False)
        excel_saved = True
    except Exception as e:
        print(f"\n[!] Excel export failed: {e}")
    return csv_output, excel_output, excel_saved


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
        base_filename, force_timestamp=force_timestamp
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
    rows = []
    processed = 0
    skipped_by_date = 0
    backup_path = make_backup_path(final_filename)
    interrupted = False

    try:
        for match_id in match_ids:
            if count is not None and len(rows) >= count:
                break
            processed += 1

            match_cache = CACHE_DIR / "matches" / f"{match_id}.json"
            match_url = (
                f"https://{region_route}.api.riotgames.com/lol/match/v5/"
                f"matches/{match_id}"
            )
            match_data = get_cached_json(client, match_url, match_cache)

            if not match_data or "info" not in match_data:
                continue

            info = match_data["info"]
            qid = info.get("queueId", 0)
            match_start_ts = info.get(
                "gameStartTimestamp", info.get("gameCreation", 0)
            )

            # Local-date range check (endpoints use UTC epoch seconds).
            if not (start_ms <= match_start_ts <= end_ms):
                skipped_by_date += 1
                continue

            if allowed_queue_ids is not None and qid not in allowed_queue_ids:
                continue

            duration_sec = resolve_duration_seconds(info)
            if (
                info.get("gameEndedInEarlySurrender", False)
                or duration_sec < 300
            ):
                continue

            me = next(
                (
                    p
                    for p in info.get("participants", [])
                    if p.get("puuid") == my_puuid
                ),
                None,
            )
            if not me:
                continue

            timeline_cache = (
                CACHE_DIR / "timelines" / f"{match_id}.json"
            )
            timeline_url = (
                f"https://{region_route}.api.riotgames.com/lol/match/v5/"
                f"matches/{match_id}/timeline"
            )
            timeline_data = get_cached_json(
                client, timeline_url, timeline_cache
            )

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

            progress = (
                f"{len(rows)}/{count}" if count else str(len(rows))
            )
            print(
                f"[{progress}] checked {processed} | "
                f"{row['match_date_utc']} | {row['queue_name']} | "
                f"{row['champion']} ({row['position']}) | "
                f"Win: {row['win']} | "
                f"1st Death: {row['first_death_timestamp'] or 'Never'} | "
                f"Lvl6: {row['level_6_timestamp']} | "
                f"ItemDiff: {row['item_1_time_diff_vs_opp'] or 'N/A'}"
            )

            if len(rows) % BACKUP_EVERY_N_MATCHES == 0:
                try:
                    write_dataframe_csv_atomic(
                        pd.DataFrame(rows), backup_path
                    )
                except Exception as e:
                    print(
                        f"[!] Could not write temporary backup "
                        f"{backup_path}: {e}"
                    )
    except KeyboardInterrupt:
        interrupted = True
        print(
            "\n[!] Interrupted by user (Ctrl+C). "
            "Saving collected matches..."
        )

    print(
        f"\n[INFO] Checked IDs: {processed}; exported matches: {len(rows)}; "
        f"skipped by local date: {skipped_by_date}."
    )

    if not rows:
        remove_file_if_exists(backup_path)
        if interrupted:
            print("\n[!] Interrupted before any match was exported.")
        else:
            print(
                "\n[!] No matches to export after queue/remake filtering. "
                "Nothing was written."
            )
        return

    if interrupted:
        export_base = final_filename.with_name(
            f"{final_filename.name}_partial"
        )
        print(
            f"[!] Partial export will be saved with suffix '_partial'."
        )
    else:
        export_base = final_filename

    csv_output, excel_output, excel_saved = save_match_export(
        rows, export_base
    )
    print(f"\n[DONE] Saved to folder '{OUTPUT_DIR}/':")
    print(f" -> CSV:   {csv_output}")
    if excel_saved:
        print(f" -> Excel: {excel_output}")
    else:
        print(f"[DONE] CSV saved: {csv_output}")

    remove_file_if_exists(backup_path)


if __name__ == "__main__":
    main()
