import os
import re
import psutil

from downloader.config import load_config, save_config
from downloader.i18n import _

try:
    import winreg
except ImportError:  # pragma: no cover - non-Windows platforms
    winreg = None


def find_osu_songs_folder(interactive: bool = True) -> str | None:
    """Locate the osu! Songs folder from config, Windows Registry, AppData, or prompt."""
    config = load_config()

    saved_osu_path = config.get("osu_path")
    if isinstance(saved_osu_path, str) and saved_osu_path:
        songs_dir = os.path.join(saved_osu_path, "Songs")
        if os.path.isdir(songs_dir):
            return songs_dir

    if winreg is not None:
        try:
            with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"osu!\DefaultIcon") as key:
                val, _ignored_type = winreg.QueryValueEx(key, "")
                path = val.split('"')[1] if '"' in val else val.split(",")[0]
                osu_dir = os.path.dirname(path)
                songs_dir = os.path.join(osu_dir, "Songs")
                if os.path.isdir(songs_dir):
                    config["osu_path"] = osu_dir
                    save_config(config)
                    return songs_dir
        except Exception:
            pass

    fallback = os.path.join(os.environ.get("LOCALAPPDATA", ""), "osu!")
    songs_fallback = os.path.join(fallback, "Songs")
    if os.path.isdir(songs_fallback):
        config["osu_path"] = fallback
        save_config(config)
        return songs_fallback

    if not interactive:
        return None

    while True:
        user_input = input(_("osu_path_prompt")).strip().strip('"')
        if user_input.lower() == "n":
            return None

        if os.path.basename(user_input).lower() == "songs":
            songs_dir = user_input
            osu_dir = os.path.dirname(user_input)
        else:
            songs_dir = os.path.join(user_input, "Songs")
            osu_dir = user_input

        if os.path.isdir(songs_dir):
            config["osu_path"] = osu_dir
            save_config(config)
            return songs_dir
        print(_("osu_path_invalid"))


def get_installed_beatmapsets(songs_dir: str | None) -> dict[str, str]:
    """Map installed beatmapset IDs (folder prefix) to their folder paths."""
    installed: dict[str, str] = {}
    if not songs_dir or not os.path.isdir(songs_dir):
        return installed

    try:
        for item in os.listdir(songs_dir):
            full_path = os.path.join(songs_dir, item)
            if os.path.isdir(full_path):
                match = re.match(r"^(\d+)(?:\s|$)", item)
                if not match:
                    match = re.match(r"^(\d+)", item)
                if match:
                    installed.setdefault(match.group(1), full_path)
    except Exception:
        pass
    return installed


def is_osu_running() -> bool:
    """Return True if osu!.exe is currently running."""
    try:
        for proc in psutil.process_iter(["name"]):
            try:
                name = proc.info.get("name")
                if name and name.lower() == "osu!.exe":
                    return True
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                pass
    except Exception:
        pass
    return False
