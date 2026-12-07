import os
import re
import time
import zipfile
from urllib.parse import unquote

import requests
from tqdm import tqdm

from downloader.config import load_config, save_config
from downloader.i18n import _

DEFAULT_HEADERS = {"User-Agent": "OsuCollectorDownloader/1.0"}
HEALTHY_STATUS_CODES = {200, 206}

MIRRORS = [
    {"name": "Mino", "url": "https://catboy.best/d/{id}"},
    {"name": "Sayobot", "url": "https://txy1.sayobot.cn/beatmaps/download/full/{id}"},
    {"name": "osu.direct", "url": "https://osu.direct/api/d/{id}"},
    {"name": "Nerinyan", "url": "https://api.nerinyan.moe/d/{id}"},
    {"name": "BeatConnect", "url": "https://beatconnect.io/b/{id}"},
]


def _probe_mirror(url: str, timeout: float = 5.0) -> float | None:
    """Measure mirror GET response latency in seconds, returning None if unhealthy."""
    for _attempt in range(2):
        try:
            start = time.perf_counter()
            with requests.get(
                url,
                timeout=timeout,
                headers=DEFAULT_HEADERS,
                stream=True,
                allow_redirects=True,
            ) as resp:
                elapsed = time.perf_counter() - start
                content_type = (resp.headers.get("content-type") or "").lower()
                if (
                    resp.status_code in HEALTHY_STATUS_CODES
                    and "text/html" not in content_type
                    and "application/json" not in content_type
                ):
                    return elapsed
        except Exception:
            time.sleep(0.3)
    return None


def get_best_mirror(force_scan: bool = False, test_id: str = "1011011") -> dict:
    """Return saved mirror or benchmark all mirrors and pick the fastest healthy one."""
    config = load_config()

    if not force_scan and "best_mirror" in config:
        saved_mirror_name = config["best_mirror"]
        for mirror in MIRRORS:
            if mirror["name"] == saved_mirror_name:
                print(f"{_('loaded_mirror')} {saved_mirror_name}")
                return mirror

    print(_("search_mirror"))
    timed_mirrors: list[tuple[float, dict]] = []
    unavailable_mirrors: list[dict] = []

    for mirror in MIRRORS:
        test_url = mirror["url"].format(id=test_id)
        latency = _probe_mirror(test_url)
        if latency is not None:
            print(f" - {mirror['name']}: {latency:.2f} s")
            timed_mirrors.append((latency, mirror))
        else:
            print(f" - {mirror['name']}: {_('mirror_unavail')}")
            unavailable_mirrors.append(mirror)

    if not timed_mirrors:
        fallback = MIRRORS[0]
        print(f"{_('mirror_all_failed')} {fallback['name']}")
        return fallback

    timed_mirrors.sort(key=lambda item: item[0])
    ranked_mirrors = [m for _lat, m in timed_mirrors] + unavailable_mirrors
    best_mirror = ranked_mirrors[0]

    print(f"{_('mirror_selected')} {best_mirror['name']}")
    config["best_mirror"] = best_mirror["name"]
    config["mirror_order"] = [m["name"] for m in ranked_mirrors]
    save_config(config)
    return best_mirror


def get_preferred_mirrors(primary_mirror: dict) -> list[dict]:
    """Return mirrors ordered by saved benchmark speed, with primary_mirror first."""
    config = load_config()
    by_name = {m["name"]: m for m in MIRRORS}
    ordered: list[dict] = [primary_mirror]
    seen = {primary_mirror["name"]}

    for name in config.get("mirror_order") or []:
        if name in by_name and name not in seen:
            ordered.append(by_name[name])
            seen.add(name)

    for mirror in MIRRORS:
        if mirror["name"] not in seen:
            ordered.append(mirror)
            seen.add(mirror["name"])

    return ordered


def parse_content_disposition_filename(
    content_disposition: str,
    beatmapset_id: int | str,
) -> str:
    """Safely extract and sanitize an .osz filename from Content-Disposition."""
    fallback = f"{beatmapset_id}.osz"
    if not content_disposition:
        return fallback

    raw_name = None
    rfc5987 = re.search(
        r"filename\*\s*=\s*utf-8''([^;\r\n]+)",
        content_disposition,
        re.IGNORECASE,
    )
    if rfc5987:
        raw_name = rfc5987.group(1).strip().strip('"')
    else:
        quoted = re.search(r'filename\s*=\s*"([^"]+)"', content_disposition, re.IGNORECASE)
        if quoted:
            raw_name = quoted.group(1)
        else:
            unquoted = re.search(r"filename\s*=\s*([^;\r\n]+)", content_disposition, re.IGNORECASE)
            if unquoted:
                raw_name = unquoted.group(1).strip()

    if not raw_name:
        return fallback

    decoded = unquote(raw_name)
    base_name = os.path.basename(decoded.replace("\\", "/"))
    sanitized = re.sub(r'[<>:"/\\|?*]', "_", base_name).strip(" .")
    if not sanitized:
        return fallback
    if not sanitized.lower().endswith(".osz"):
        sanitized += ".osz"
    return sanitized


def ordered_mirrors(primary_mirror: dict, mirrors: list[dict] | None = None) -> list[dict]:
    """Return mirror list starting with primary_mirror followed by fallbacks."""
    pool = mirrors or MIRRORS
    return [primary_mirror] + [m for m in pool if m["name"] != primary_mirror["name"]]


def _cleanup_file(path: str) -> None:
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


def _parse_retry_after(header_value: str | None, default_seconds: int = 120) -> int:
    if not header_value:
        return default_seconds
    try:
        seconds = int(float(header_value.strip()))
        return max(30, min(seconds, 3600))
    except (ValueError, TypeError):
        return default_seconds


def find_cached_osz(download_dir: str, beatmapset_id: int | str) -> str | None:
    """Return an existing valid .osz in download_dir for beatmapset_id, if present."""
    if not os.path.isdir(download_dir):
        return None
    prefix = str(beatmapset_id)
    pattern = re.compile(rf"^{re.escape(prefix)}(?:\s|\.|$).*\.osz$", re.IGNORECASE)
    for name in os.listdir(download_dir):
        if pattern.match(name):
            full_path = os.path.join(download_dir, name)
            if os.path.isfile(full_path) and zipfile.is_zipfile(full_path):
                return full_path
    return None


class MirrorDownloadSession:
    """Manages HTTP keep-alive and temporary mirror cooldowns in speed-priority order."""

    def __init__(
        self,
        primary_mirror: dict,
        mirrors: list[dict] | None = None,
        consecutive_404_threshold: int = 3,
    ) -> None:
        pool = list(mirrors) if mirrors is not None else get_preferred_mirrors(primary_mirror)
        self.preferred_order = ordered_mirrors(primary_mirror, pool)
        self.consecutive_404_threshold = consecutive_404_threshold
        self._cooldown_until: dict[str, float] = {}
        self._consecutive_404s: dict[str, int] = {}
        self._last_used_mirror: str | None = primary_mirror["name"]
        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)

    @property
    def active_mirror(self) -> dict:
        """Return the highest-priority mirror currently not on cooldown."""
        return self.get_candidates()[0]

    def close(self) -> None:
        self.session.close()

    def __enter__(self) -> "MirrorDownloadSession":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def _is_on_cooldown(self, mirror_name: str, now: float) -> bool:
        return self._cooldown_until.get(mirror_name, 0.0) > now

    def _set_cooldown(self, mirror_name: str, seconds: int, reason: str, now: float) -> None:
        self._cooldown_until[mirror_name] = now + seconds
        print(_("mirror_cooldown", mirror=mirror_name, seconds=seconds, reason=reason))

    def get_candidates(self, now: float | None = None) -> list[dict]:
        """Return mirrors in preferred speed order, skipping those currently on cooldown."""
        current = time.monotonic() if now is None else now
        ready = [
            m for m in self.preferred_order if not self._is_on_cooldown(m["name"], current)
        ]
        if ready:
            return ready
        # If every mirror is on cooldown, try them ordered by earliest expiry.
        return sorted(
            self.preferred_order,
            key=lambda m: self._cooldown_until.get(m["name"], 0.0),
        )

    def download_beatmap(
        self,
        beatmapset_id: int | str,
        download_dir: str,
        timeout: tuple[int, int] = (10, 30),
    ) -> str | None:
        """Download beatmapset .osz using adaptive mirror fallback and cooldowns."""
        candidates = self.get_candidates()

        for idx, mirror in enumerate(candidates):
            name = mirror["name"]
            url = mirror["url"].format(id=beatmapset_id)
            part_path = os.path.join(download_dir, f"{beatmapset_id}.{name}.osz.part")
            failure_reason = None
            now = time.monotonic()

            try:
                with self.session.get(url, stream=True, timeout=timeout) as response:
                    status = response.status_code
                    if status != 200:
                        failure_reason = f"HTTP {status}"
                        print(_("dl_failed", id=beatmapset_id, mirror=name, code=status))
                        if status == 429:
                            retry_s = _parse_retry_after(response.headers.get("Retry-After"))
                            self._set_cooldown(name, retry_s, "HTTP 429", now)
                        elif status in (403, 500, 502, 503, 504, 530):
                            self._set_cooldown(name, 90, f"HTTP {status}", now)
                        elif status == 404:
                            count = self._consecutive_404s.get(name, 0) + 1
                            self._consecutive_404s[name] = count
                            if count >= self.consecutive_404_threshold:
                                self._consecutive_404s[name] = 0
                                self._set_cooldown(name, 180, f"{count}x 404", now)
                    else:
                        content_type = (response.headers.get("content-type") or "").lower()
                        if "text/html" in content_type or "application/json" in content_type:
                            failure_reason = content_type.split(";")[0]
                            print(_("dl_invalid_zip", id=beatmapset_id, mirror=name))
                            self._set_cooldown(name, 60, failure_reason, now)
                        else:
                            filename = parse_content_disposition_filename(
                                response.headers.get("content-disposition", ""),
                                beatmapset_id,
                            )
                            filepath = os.path.join(download_dir, filename)
                            total_size = int(response.headers.get("content-length") or 0)

                            with open(part_path, "wb") as f, tqdm(
                                desc=filename[:30] + ("..." if len(filename) > 30 else ""),
                                total=total_size,
                                unit="iB",
                                unit_scale=True,
                                unit_divisor=1024,
                                bar_format="{desc:<32} |{bar:40}| {percentage:3.0f}% [{n_fmt}/{total_fmt}, {rate_fmt}]",
                                ascii=" -#",
                            ) as bar:
                                for chunk in response.iter_content(chunk_size=8192):
                                    if not chunk:
                                        continue
                                    written = f.write(chunk)
                                    bar.update(written)

                            if not zipfile.is_zipfile(part_path):
                                _cleanup_file(part_path)
                                failure_reason = "invalid zip"
                                print(_("dl_invalid_zip", id=beatmapset_id, mirror=name))
                            else:
                                os.replace(part_path, filepath)
                                self._consecutive_404s[name] = 0
                                if self._last_used_mirror and self._last_used_mirror != name:
                                    print(_("mirror_promoted", mirror=name))
                                self._last_used_mirror = name
                                return filepath
            except Exception as e:
                _cleanup_file(part_path)
                failure_reason = str(e)
                print(_("dl_error", id=beatmapset_id, mirror=name, error=str(e)))
                self._set_cooldown(name, 60, "network error", now)

            if idx + 1 < len(candidates):
                next_mirror = candidates[idx + 1]["name"]
                print(
                    _(
                        "mirror_fallback",
                        failed=name,
                        reason=failure_reason or "error",
                        next_mirror=next_mirror,
                    )
                )

        print(_("dl_all_failed", id=beatmapset_id))
        return None


def download_beatmap(
    beatmapset_id: int | str,
    download_dir: str,
    primary_mirror: dict,
    mirrors: list[dict] | None = None,
    timeout: tuple[int, int] = (10, 30),
) -> str | None:
    """Single-shot convenience wrapper around MirrorDownloadSession."""
    with MirrorDownloadSession(primary_mirror, mirrors=mirrors) as dl_session:
        return dl_session.download_beatmap(beatmapset_id, download_dir, timeout=timeout)
