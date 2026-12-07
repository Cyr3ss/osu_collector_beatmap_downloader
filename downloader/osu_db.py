import hashlib
import os
import shutil
import struct
import zipfile
from typing import BinaryIO, Iterable


DEFAULT_DB_VERSION = 20240101


def _read_exact(f: BinaryIO, size: int) -> bytes:
    data = f.read(size)
    if len(data) != size:
        raise ValueError(f"Unexpected end of file while reading {size} bytes")
    return data


def read_uleb128(f: BinaryIO) -> int:
    """Read an unsigned LEB128 integer from a binary stream."""
    result = 0
    shift = 0
    while True:
        byte = _read_exact(f, 1)[0]
        result |= (byte & 0x7F) << shift
        if (byte & 0x80) == 0:
            return result
        shift += 7


def write_uleb128(f: BinaryIO, value: int) -> None:
    """Write a non-negative integer in unsigned LEB128 format."""
    if value < 0:
        raise ValueError("ULEB128 value must be non-negative")
    while True:
        byte = value & 0x7F
        value >>= 7
        if value != 0:
            byte |= 0x80
        f.write(bytes([byte]))
        if value == 0:
            return


def read_osu_string(f: BinaryIO) -> str:
    """Read an osu! binary string (0x00 for empty, or 0x0b + ULEB128 len + UTF-8)."""
    marker = _read_exact(f, 1)[0]
    if marker == 0x00:
        return ""
    if marker == 0x0B:
        length = read_uleb128(f)
        if length == 0:
            return ""
        return _read_exact(f, length).decode("utf-8")
    raise ValueError(f"Invalid osu! string marker: 0x{marker:02x}")


def write_osu_string(f: BinaryIO, s: str) -> None:
    """Write an osu! binary string."""
    if not s:
        f.write(b"\x00")
        return
    encoded = s.encode("utf-8")
    f.write(b"\x0b")
    write_uleb128(f, len(encoded))
    f.write(encoded)


def get_osz_md5s(filepath: str) -> list[str]:
    """Return lowercase MD5 hashes for all .osu files inside a .osz archive."""
    md5s: list[str] = []
    try:
        with zipfile.ZipFile(filepath, "r") as z:
            for info in z.infolist():
                if not info.is_dir() and info.filename.lower().endswith(".osu"):
                    content = z.read(info)
                    md5s.append(hashlib.md5(content).hexdigest().lower())
    except Exception:
        pass
    return md5s


def get_local_folder_md5s(folder_path: str) -> list[str]:
    """Return lowercase MD5 hashes for all .osu files in a beatmapset folder."""
    md5s: list[str] = []
    try:
        for entry in sorted(os.listdir(folder_path)):
            if entry.lower().endswith(".osu"):
                full_path = os.path.join(folder_path, entry)
                if os.path.isfile(full_path):
                    with open(full_path, "rb") as file:
                        md5s.append(hashlib.md5(file.read()).hexdigest().lower())
    except Exception:
        pass
    return md5s


def select_matching_md5s(
    available_md5s: Iterable[str],
    target_checksums: set[str],
) -> list[str]:
    """Filter beatmap MD5s to those present in the OsuCollector collection.

    Falls back to all available MD5s if no target checksums were provided or if
    none match (e.g., when a beatmapset was updated after the collection entry).
    """
    normalized_available = list(
        dict.fromkeys(m.strip().lower() for m in available_md5s if m)
    )
    if not normalized_available:
        return []

    if not target_checksums:
        return normalized_available

    matched = [m for m in normalized_available if m in target_checksums]
    if matched:
        return matched

    return normalized_available


def read_collection_db(db_path: str) -> tuple[int, dict[str, list[str]]]:
    """Parse an existing osu! collection.db file into (version, collections)."""
    with open(db_path, "rb") as f:
        version = struct.unpack("<I", _read_exact(f, 4))[0]
        num_collections = struct.unpack("<I", _read_exact(f, 4))[0]

        collections: dict[str, list[str]] = {}
        for _ in range(num_collections):
            name = read_osu_string(f)
            num_maps = struct.unpack("<I", _read_exact(f, 4))[0]
            maps = [read_osu_string(f) for _ in range(num_maps)]
            if name in collections:
                existing = set(collections[name])
                for m in maps:
                    if m not in existing:
                        collections[name].append(m)
                        existing.add(m)
            else:
                collections[name] = list(dict.fromkeys(maps))

    return version, collections


def update_collection_db(
    db_path: str,
    collection_name: str,
    new_md5s: Iterable[str],
) -> int:
    """Create or update an osu! collection.db entry atomically with .bak backup.

    Returns the number of newly added beatmap hashes (or total written for a new collection).
    """
    safe_name = (collection_name or "").strip() or "Unknown Collection"
    unique_new = list(dict.fromkeys(m.strip().lower() for m in new_md5s if m))

    if not os.path.exists(db_path):
        version = DEFAULT_DB_VERSION
        collections: dict[str, list[str]] = {safe_name: unique_new}
        added_count = len(unique_new)
    else:
        version, collections = read_collection_db(db_path)
        if safe_name in collections:
            existing = set(collections[safe_name])
            added_count = 0
            for m in unique_new:
                if m not in existing:
                    collections[safe_name].append(m)
                    existing.add(m)
                    added_count += 1
        else:
            collections[safe_name] = unique_new
            added_count = len(unique_new)

    temp_path = db_path + ".tmp"
    with open(temp_path, "wb") as f:
        f.write(struct.pack("<I", version))
        f.write(struct.pack("<I", len(collections)))
        for name, maps in collections.items():
            write_osu_string(f, name)
            f.write(struct.pack("<I", len(maps)))
            for md5 in maps:
                write_osu_string(f, md5)

    if os.path.exists(db_path):
        bak_path = db_path + ".bak"
        shutil.copy2(db_path, bak_path)

    os.replace(temp_path, db_path)
    return added_count
