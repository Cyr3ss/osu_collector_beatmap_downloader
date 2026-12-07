import json
import os
import sys


def get_app_dir() -> str:
    """Return the directory where the executable or project root lives."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_config_path() -> str:
    """Return the absolute path to config.json."""
    return os.path.join(get_app_dir(), "config.json")


def get_download_dir() -> str:
    """Return the absolute path to the temporary downloads directory."""
    return os.path.join(get_app_dir(), "downloads")


def load_config(config_path: str | None = None) -> dict:
    """Load configuration from JSON, returning an empty dict on failure."""
    path = config_path or get_config_path()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return data
        except Exception:
            pass
    return {}


def save_config(config: dict, config_path: str | None = None) -> None:
    """Persist configuration dictionary to JSON."""
    path = config_path or get_config_path()
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=4, ensure_ascii=False)
    except Exception as e:
        print(f"Config save error: {e}")
