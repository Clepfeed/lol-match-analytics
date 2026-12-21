"""Riot API client, rate limiting and on-disk caching."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sys
import time
from urllib.parse import quote

import requests

from .timeline import SPELL_MAP

CACHE_DIR = Path(".cache")
DDRAGON_CACHE_DIR = CACHE_DIR / "ddragon"
ACCOUNT_CACHE_FILE = CACHE_DIR / "accounts.json"
ACCOUNT_CACHE_TTL_SECONDS = 24 * 60 * 60
DDRAGON_VERSIONS_TTL_SECONDS = 24 * 60 * 60

MATCH_REGIONS = ["europe", "americas", "asia", "sea"]
# account-v1 has no 'sea' cluster (SEA accounts live on 'asia').
ACCOUNT_REGIONS = ["europe", "americas", "asia"]

MAX_MATCH_IDS_BATCH = 100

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
