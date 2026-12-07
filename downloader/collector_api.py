from dataclasses import dataclass, field
import re
from urllib.parse import parse_qs, urlparse

import requests

DEFAULT_HEADERS = {"User-Agent": "OsuCollectorDownloader/1.0"}
HEX_MD5_RE = re.compile(r"^[0-9a-f]{32}$")


@dataclass
class CollectionFilter:
    """Optional filter parameters parsed from an OsuCollector collection URL."""

    stars_min: float | None = None
    stars_max: float | None = None
    bpm_min: float | None = None
    bpm_max: float | None = None
    statuses: set[str] = field(default_factory=set)
    modes: set[str] = field(default_factory=set)
    search: str = ""

    @property
    def is_active(self) -> bool:
        return any(
            [
                self.stars_min is not None,
                self.stars_max is not None,
                self.bpm_min is not None,
                self.bpm_max is not None,
                bool(self.statuses),
                bool(self.modes),
                bool(self.search),
            ]
        )

    def describe(self) -> str:
        parts: list[str] = []
        if self.stars_min is not None or self.stars_max is not None:
            lo = f"{self.stars_min:g}" if self.stars_min is not None else "0"
            hi = f"{self.stars_max:g}" if self.stars_max is not None else "∞"
            parts.append(f"stars {lo}-{hi}")
        if self.bpm_min is not None or self.bpm_max is not None:
            lo = f"{self.bpm_min:g}" if self.bpm_min is not None else "0"
            hi = f"{self.bpm_max:g}" if self.bpm_max is not None else "∞"
            parts.append(f"bpm {lo}-{hi}")
        if self.statuses:
            parts.append(f"status={','.join(sorted(self.statuses))}")
        if self.modes:
            parts.append(f"mode={','.join(sorted(self.modes))}")
        if self.search:
            parts.append(f"search='{self.search}'")
        return ", ".join(parts)


@dataclass
class BeatmapsetEntry:
    """Represents a beatmapset in a collection and the target difficulty MD5s."""

    beatmapset_id: int
    target_checksums: set[str] = field(default_factory=set)


@dataclass
class CollectionData:
    """Parsed collection metadata, beatmapsets, and unsubmitted checksums."""

    collection_id: str
    name: str
    beatmapsets: list[BeatmapsetEntry]
    unknown_checksums: list[str] = field(default_factory=list)

    @property
    def total_target_difficulties(self) -> int:
        count = sum(len(entry.target_checksums) for entry in self.beatmapsets)
        return count + len(self.unknown_checksums)


def extract_collection_id(url_or_id: str) -> str | None:
    """Extract numeric OsuCollector collection ID from a URL or raw ID string."""
    text = url_or_id.strip()
    if not text:
        return None

    if text.isdigit():
        return text

    match = re.search(r"collections/(\d+)", text, re.IGNORECASE)
    if match:
        return match.group(1)

    match = re.search(r"(?:^|[/?#=])(\d+)(?:$|[/?#&])", text)
    if match:
        return match.group(1)

    return None


def _parse_range_param(raw_value: str) -> tuple[float | None, float | None]:
    parts = [p.strip() for p in raw_value.split(",")]
    if len(parts) == 1:
        try:
            return float(parts[0]), None
        except ValueError:
            return None, None

    def _to_float(val: str) -> float | None:
        if not val:
            return None
        try:
            return float(val)
        except ValueError:
            return None

    return _to_float(parts[0]), _to_float(parts[1])


def parse_collection_filters(url_or_id: str) -> CollectionFilter:
    """Extract OsuCollector filter query parameters (stars, bpm, status, mode, search)."""
    text = url_or_id.strip()
    if "?" not in text:
        return CollectionFilter()

    parsed = urlparse(text)
    query = parse_qs(parsed.query, keep_blank_values=False)

    stars_min = stars_max = None
    if "stars" in query and query["stars"]:
        stars_min, stars_max = _parse_range_param(query["stars"][0])

    bpm_min = bpm_max = None
    if "bpm" in query and query["bpm"]:
        bpm_min, bpm_max = _parse_range_param(query["bpm"][0])

    statuses: set[str] = set()
    if "status" in query and query["status"]:
        for item in query["status"][0].split(","):
            s = item.strip().lower()
            if s and s not in ("any", "all"):
                statuses.add(s)
                if s == "ranked":
                    statuses.add("approved")

    modes: set[str] = set()
    for key in ("mode", "modes"):
        if key in query and query[key]:
            for item in query[key][0].split(","):
                m = item.strip().lower()
                if m and m not in ("any", "all"):
                    modes.add(m)

    search = ""
    if "search" in query and query["search"]:
        search = query["search"][0].strip()

    return CollectionFilter(
        stars_min=stars_min,
        stars_max=stars_max,
        bpm_min=bpm_min,
        bpm_max=bpm_max,
        statuses=statuses,
        modes=modes,
        search=search,
    )


def matches_filter(beatmap: dict, flt: CollectionFilter) -> bool:
    """Return True if a beatmapsv2 entry satisfies all active CollectionFilter rules."""
    if flt.stars_min is not None or flt.stars_max is not None:
        sr = beatmap.get("difficulty_rating")
        if sr is None:
            return False
        try:
            sr_val = float(sr)
        except (TypeError, ValueError):
            return False
        if flt.stars_min is not None and sr_val < flt.stars_min:
            return False
        if flt.stars_max is not None and sr_val > flt.stars_max:
            return False

    if flt.bpm_min is not None or flt.bpm_max is not None:
        bpm = beatmap.get("bpm")
        if bpm is None and isinstance(beatmap.get("beatmapset"), dict):
            bpm = beatmap["beatmapset"].get("bpm")
        if bpm is None:
            return False
        try:
            bpm_val = float(bpm)
        except (TypeError, ValueError):
            return False
        if flt.bpm_min is not None and bpm_val < flt.bpm_min:
            return False
        if flt.bpm_max is not None and bpm_val > flt.bpm_max:
            return False

    if flt.statuses:
        status = (beatmap.get("status") or "").strip().lower()
        if not status and isinstance(beatmap.get("beatmapset"), dict):
            status = (beatmap["beatmapset"].get("status") or "").strip().lower()
        if status not in flt.statuses:
            return False

    if flt.modes:
        mode = (beatmap.get("mode") or "").strip().lower()
        if mode not in flt.modes:
            return False

    if flt.search:
        bmset = beatmap.get("beatmapset") if isinstance(beatmap.get("beatmapset"), dict) else {}
        haystack = " ".join(
            str(x)
            for x in (
                beatmap.get("id", ""),
                beatmap.get("beatmapset_id", ""),
                beatmap.get("version", ""),
                bmset.get("artist", ""),
                bmset.get("artist_unicode", ""),
                bmset.get("title", ""),
                bmset.get("title_unicode", ""),
                bmset.get("creator", ""),
            )
            if x
        ).lower()
        for token in flt.search.lower().split():
            if token not in haystack:
                return False

    return True


def _normalize_md5(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    cleaned = value.strip().lower()
    if HEX_MD5_RE.match(cleaned):
        return cleaned
    return None


def _merge_beatmap(
    sets_by_id: dict[int, set[str]],
    beatmapset_id: object,
    checksum: object,
) -> None:
    if beatmapset_id is None:
        return
    try:
        sid = int(beatmapset_id)
    except (TypeError, ValueError):
        return

    checksums = sets_by_id.setdefault(sid, set())
    md5 = _normalize_md5(checksum)
    if md5:
        checksums.add(md5)


def _fetch_beatmapsv2(
    collection_id: str,
    sets_by_id: dict[int, set[str]],
    timeout: int,
    session: requests.Session | None = None,
    collection_filter: CollectionFilter | None = None,
) -> None:
    """Fetch paginated beatmapsv2 entries and optionally filter them client-side."""
    client = session or requests.Session()
    close_after = session is None
    cursor = None
    max_pages = 500
    active_filter = collection_filter if (collection_filter and collection_filter.is_active) else None

    try:
        for _ in range(max_pages):
            params: dict[str, object] = {"perPage": 100}
            if cursor is not None:
                params["cursor"] = cursor

            url = f"https://osucollector.com/api/collections/{collection_id}/beatmapsv2"
            resp = client.get(url, params=params, headers=DEFAULT_HEADERS, timeout=timeout)
            resp.raise_for_status()
            page = resp.json()

            for bm in page.get("beatmaps") or []:
                if not isinstance(bm, dict):
                    continue
                if active_filter and not matches_filter(bm, active_filter):
                    continue
                sid = bm.get("beatmapset_id")
                if sid is None and isinstance(bm.get("beatmapset"), dict):
                    sid = bm["beatmapset"].get("id")
                _merge_beatmap(sets_by_id, sid, bm.get("checksum"))

            if not page.get("hasMore") or page.get("nextPageCursor") is None:
                break
            cursor = page["nextPageCursor"]
    finally:
        if close_after:
            client.close()


def parse_collection_payload(collection_id: str, data: dict) -> tuple[CollectionData, int]:
    """Parse OsuCollector collection JSON into CollectionData and expected beatmap count."""
    raw_name = data.get("name")
    coll_name = raw_name.strip() if isinstance(raw_name, str) and raw_name.strip() else "Unknown Collection"

    sets_by_id: dict[int, set[str]] = {}
    extracted_beatmaps = 0

    for bmset in data.get("beatmapsets") or []:
        if not isinstance(bmset, dict):
            continue
        sid = bmset.get("id")
        if sid is None:
            continue
        try:
            sid_int = int(sid)
        except (TypeError, ValueError):
            continue

        checksums = sets_by_id.setdefault(sid_int, set())
        for bm in bmset.get("beatmaps") or []:
            if not isinstance(bm, dict):
                continue
            extracted_beatmaps += 1
            md5 = _normalize_md5(bm.get("checksum"))
            if md5:
                checksums.add(md5)

    unknown_checksums: list[str] = []
    seen_unknown: set[str] = set()
    for item in data.get("unknownChecksums") or []:
        raw_md5 = item.get("checksum") if isinstance(item, dict) else item
        md5 = _normalize_md5(raw_md5)
        if md5 and md5 not in seen_unknown:
            seen_unknown.add(md5)
            unknown_checksums.append(md5)

    total_count = int(data.get("beatmapCount") or 0)
    unsubmitted_count = int(data.get("unsubmittedBeatmapCount") or 0)
    expected_submitted = max(0, total_count - unsubmitted_count)

    entries = [
        BeatmapsetEntry(beatmapset_id=sid, target_checksums=checksums)
        for sid, checksums in sets_by_id.items()
    ]
    collection = CollectionData(
        collection_id=collection_id,
        name=coll_name,
        beatmapsets=entries,
        unknown_checksums=unknown_checksums,
    )
    missing_count = max(0, expected_submitted - extracted_beatmaps)
    return collection, missing_count


def get_collection_info(
    collection_id: str,
    timeout: int = 15,
    session: requests.Session | None = None,
    collection_filter: CollectionFilter | None = None,
) -> CollectionData | None:
    """Fetch collection metadata, beatmapsets, and exact difficulty checksums."""
    client = session or requests.Session()
    close_after = session is None
    api_url = f"https://osucollector.com/api/collections/{collection_id}"

    try:
        response = client.get(api_url, headers=DEFAULT_HEADERS, timeout=timeout)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, dict):
            return None

        collection, missing_count = parse_collection_payload(collection_id, data)

        if collection_filter and collection_filter.is_active:
            filtered_sets: dict[int, set[str]] = {}
            _fetch_beatmapsv2(
                collection_id,
                filtered_sets,
                timeout=timeout,
                session=client,
                collection_filter=collection_filter,
            )
            collection.beatmapsets = [
                BeatmapsetEntry(beatmapset_id=sid, target_checksums=checksums)
                for sid, checksums in filtered_sets.items()
            ]
            collection.unknown_checksums = []
            return collection

        if missing_count > 0:
            sets_by_id = {
                entry.beatmapset_id: set(entry.target_checksums)
                for entry in collection.beatmapsets
            }
            _fetch_beatmapsv2(
                collection_id,
                sets_by_id,
                timeout=timeout,
                session=client,
            )
            collection.beatmapsets = [
                BeatmapsetEntry(beatmapset_id=sid, target_checksums=checksums)
                for sid, checksums in sets_by_id.items()
            ]
        return collection
    except Exception as e:
        print(f"API Error: {e}")
        return None
    finally:
        if close_after:
            client.close()
