import os
import shutil
import time

from downloader.collector_api import (
    BeatmapsetEntry,
    extract_collection_id,
    get_collection_info,
    parse_collection_filters,
)
from downloader.config import get_download_dir, load_config, save_config
from downloader.i18n import TEXTS, _, set_language
from downloader.mirrors import (
    MirrorDownloadSession,
    find_cached_osz,
    get_best_mirror,
)
from downloader.osu_client import (
    find_osu_songs_folder,
    get_installed_beatmapsets,
    is_osu_running,
)
from downloader.osu_db import (
    get_local_folder_md5s,
    get_osz_md5s,
    select_matching_md5s,
    update_collection_db,
)


def setup_language() -> None:
    """Load saved UI language or prompt the user on first run."""
    config = load_config()
    saved_lang = config.get("language")
    if saved_lang in TEXTS:
        set_language(saved_lang)
        return

    while True:
        choice = input(TEXTS["en"]["lang_prompt"]).strip()
        if choice == "1":
            lang = "en"
            break
        if choice == "2":
            lang = "ru"
            break
        print(TEXTS["en"]["lang_invalid"])

    set_language(lang)
    config["language"] = lang
    save_config(config)


def _handle_download_collection(active_mirror: dict, download_dir: str) -> None:
    url = input(_("enter_url")).strip()
    if not url:
        return

    collection_id = extract_collection_id(url)
    if not collection_id:
        print(_("invalid_id"))
        return

    collection_filter = parse_collection_filters(url)
    print(_("fetching_info", id=collection_id))
    if collection_filter.is_active:
        print(_("applying_filters", filters=collection_filter.describe()))
    collection = get_collection_info(
        collection_id,
        collection_filter=collection_filter,
    )
    if not collection or not collection.beatmapsets:
        print(_("coll_error"))
        return

    print(
        _(
            "coll_contains",
            name=collection.name,
            count=len(collection.beatmapsets),
            maps=collection.total_target_difficulties,
        )
    )
    confirm = input(_("start_dl")).strip().lower()
    if confirm != "y":
        print(_("dl_cancelled"))
        return

    osu_songs_dir = find_osu_songs_folder()
    installed_sets = get_installed_beatmapsets(osu_songs_dir)

    downloaded_entries: list[tuple[BeatmapsetEntry, str]] = []
    skipped_entries: list[tuple[BeatmapsetEntry, str]] = []

    total_sets = len(collection.beatmapsets)
    with MirrorDownloadSession(active_mirror) as dl_session:
        for idx, entry in enumerate(collection.beatmapsets, 1):
            bm_id_str = str(entry.beatmapset_id)
            print(_("map_progress", current=idx, total=total_sets, id=bm_id_str))

            if bm_id_str in installed_sets:
                print(_("map_skipped", id=bm_id_str))
                skipped_entries.append((entry, installed_sets[bm_id_str]))
                continue

            cached_path = find_cached_osz(download_dir, entry.beatmapset_id)
            if cached_path:
                print(_("map_cached", id=bm_id_str))
                downloaded_entries.append((entry, cached_path))
                continue

            filepath = dl_session.download_beatmap(entry.beatmapset_id, download_dir)
            if filepath:
                downloaded_entries.append((entry, filepath))
            time.sleep(0.5)

    print(
        _(
            "dl_complete",
            success=len(downloaded_entries),
            total=total_sets,
            skipped=len(skipped_entries),
        )
    )

    if not downloaded_entries and not skipped_entries:
        return

    if not osu_songs_dir:
        print(_("osu_not_found"))
        print(f"{_('files_saved_in')} {os.path.abspath(download_dir)}")
        return

    print(f"{_('found_osu')} {osu_songs_dir}")
    osu_dir = os.path.dirname(osu_songs_dir)
    osu_exe_path = os.path.join(osu_dir, "osu!.exe")

    create_coll = input(_("ask_collection", name=collection.name)).strip().lower()
    if create_coll == "y":
        if is_osu_running():
            print(_("close_osu_warning"))
            while is_osu_running():
                input(_("close_osu_prompt"))

        print(_("calc_hashes"))
        all_md5s: list[str] = []

        for entry, fpath in downloaded_entries:
            all_md5s.extend(select_matching_md5s(get_osz_md5s(fpath), entry.target_checksums))

        for entry, folder_path in skipped_entries:
            all_md5s.extend(
                select_matching_md5s(get_local_folder_md5s(folder_path), entry.target_checksums)
            )

        all_md5s.extend(collection.unknown_checksums)
        unique_md5s = list(dict.fromkeys(all_md5s))

        db_path = os.path.join(osu_dir, "collection.db")
        try:
            update_collection_db(db_path, collection.name, unique_md5s)
            print(_("collection_created", count=len(unique_md5s), name=collection.name))
        except Exception as e:
            print(f"\n❌ Error updating collection.db: {e}")

    if downloaded_entries:
        print(_("moving_files"))
        moved_count = 0
        for _entry, file_path in downloaded_entries:
            try:
                filename = os.path.basename(file_path)
                target_path = os.path.join(osu_songs_dir, filename)
                if os.path.exists(target_path):
                    os.remove(target_path)
                shutil.move(file_path, target_path)
                moved_count += 1
            except Exception as e:
                print(_("move_error", file=file_path, error=str(e)))
        print(_("install_success", count=moved_count))

    print(_("press_f5"))

    if os.path.exists(osu_exe_path) and not is_osu_running():
        launch_choice = input(_("launch_osu")).strip().lower()
        if launch_choice == "y":
            print(_("launching"))
            try:
                os.startfile(osu_exe_path)
            except Exception as e:
                print(f"{_('launch_fail')} {e}")


def run() -> None:
    """Run the interactive CLI application."""
    setup_language()

    download_dir = get_download_dir()
    try:
        os.makedirs(download_dir, exist_ok=True)
    except Exception as e:
        print(
            f"\nFATAL ERROR: Could not create '{download_dir}' folder. "
            f"Check folder permissions!\nError: {e}"
        )
        return

    print("=" * 50)
    print(_("welcome"))
    print("=" * 50)

    active_mirror = get_best_mirror()

    while True:
        print(_("menu"))
        print(_("menu_1"))
        print(_("menu_2"))
        print(_("menu_3"))

        choice = input(_("choice")).strip()
        if choice == "1":
            _handle_download_collection(active_mirror, download_dir)
        elif choice == "2":
            active_mirror = get_best_mirror(force_scan=True)
        elif choice == "3":
            print(_("exit_msg"))
            break
        else:
            print(_("invalid_choice"))
