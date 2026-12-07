TEXTS = {
    "en": {
        "lang_prompt": "Choose language / Выберите язык (1 = English, 2 = Русский): ",
        "lang_invalid": "Invalid choice. / Неверный выбор.",
        "search_mirror": "\nSearching for the fastest mirror...",
        "loaded_mirror": "\nLoaded saved mirror from config:",
        "mirror_unavail": "Unavailable",
        "mirror_selected": "✅ Selected mirror:",
        "mirror_all_failed": "⚠️ Could not reach any mirror during check; defaulting to:",
        "mirror_fallback": "Mirror {failed} failed ({reason}), trying {next_mirror}...",
        "mirror_cooldown": "Mirror {mirror} paused for {seconds}s ({reason}).",
        "mirror_promoted": "Switched primary mirror to {mirror} for remaining maps.",
        "osu_not_found": "❌ Could not automatically find osu! folder on this computer.",
        "files_saved_in": "Downloaded files are located in:",
        "welcome": " Welcome to OsuCollector Downloader! ",
        "menu": "\nMenu:",
        "menu_1": "1. Download collection",
        "menu_2": "2. Find best mirror again",
        "menu_3": "3. Exit",
        "choice": "\nChoose an action (1-3): ",
        "invalid_choice": "Invalid choice. Please enter 1, 2, or 3.",
        "enter_url": "Enter collection link (or just ID): ",
        "invalid_id": "Could not recognize collection ID from the link.",
        "fetching_info": "\nFetching info for collection {id}...",
        "applying_filters": "Applying URL filters ({filters}) — loading detailed beatmap metadata...",
        "coll_error": "Collection is empty, not found, or an error occurred.",
        "coll_contains": "Collection '{name}' contains {count} beatmapsets ({maps} difficulties).",
        "start_dl": "Start downloading? (y/n): ",
        "dl_cancelled": "Download cancelled.",
        "map_progress": "\nMap {current} of {total} (ID: {id}):",
        "map_skipped": "Map {id} is already installed, skipping download.",
        "map_cached": "Map {id} already exists in downloads cache, skipping download.",
        "dl_complete": "\nDownload complete! Successfully downloaded {success} out of {total} maps ({skipped} skipped).",
        "dl_failed": "Failed to download {id} from {mirror}. Code: {code}",
        "dl_invalid_zip": "Downloaded file for {id} from {mirror} is not a valid .osz archive.",
        "dl_error": "Error downloading {id} from {mirror}: {error}",
        "dl_all_failed": "❌ Failed to download beatmapset {id} from all available mirrors.",
        "found_osu": "\nFound osu! Songs folder:",
        "moving_files": "Moving files automatically...",
        "move_error": "Error moving {file}: {error}",
        "install_success": "✅ Successfully installed {count} maps!",
        "press_f5": "Now just open osu! and press F5 in song selection menu to load them.",
        "launch_osu": "\nDo you want to launch osu! right now? (y/n): ",
        "launching": "Launching game...",
        "launch_fail": "Failed to launch the game:",
        "exit_msg": "Exiting program. Have fun playing!",
        "ask_collection": "Do you want to automatically create a collection named '{name}' in-game for these maps? (y/n): ",
        "close_osu_warning": "\n⚠️ WARNING: osu! is currently running! Modifying the collection database while the game is open WILL corrupt or overwrite the changes.",
        "close_osu_prompt": "Please close osu! and press Enter to continue...",
        "calc_hashes": "Extracting matching beatmap hashes for the collection...",
        "collection_created": "✅ Added {count} beatmap difficulties to collection '{name}'!",
        "osu_path_prompt": "\nCould not auto-detect osu! folder. Please enter the full path to your osu! folder (or 'n' to skip): ",
        "osu_path_invalid": "Invalid path or 'Songs' folder not found inside. Try again.",
    },
    "ru": {
        "lang_prompt": "Choose language / Выберите язык (1 = English, 2 = Русский): ",
        "lang_invalid": "Invalid choice. / Неверный выбор.",
        "search_mirror": "\nПоиск самого быстрого зеркала для скачивания...",
        "loaded_mirror": "\nЗагружено сохраненное зеркало из конфига:",
        "mirror_unavail": "Недоступно",
        "mirror_selected": "✅ Выбрано зеркало:",
        "mirror_all_failed": "⚠️ Не удалось достучаться ни до одного зеркала при проверке; выбрано по умолчанию:",
        "mirror_fallback": "Зеркало {failed} не ответило ({reason}), пробуем {next_mirror}...",
        "mirror_cooldown": "Зеркало {mirror} поставлено на паузу на {seconds} с ({reason}).",
        "mirror_promoted": "Основное зеркало переключено на {mirror} для оставшихся карт.",
        "osu_not_found": "❌ Не удалось автоматически найти папку osu! на этом компьютере.",
        "files_saved_in": "Скачанные файлы находятся в папке:",
        "welcome": " Добро пожаловать в OsuCollector Downloader! ",
        "menu": "\nМеню:",
        "menu_1": "1. Скачать коллекцию",
        "menu_2": "2. Найти лучшее зеркало заново",
        "menu_3": "3. Выход",
        "choice": "\nВыберите действие (1-3): ",
        "invalid_choice": "Неверный выбор. Пожалуйста, введи 1, 2 или 3.",
        "enter_url": "Введите ссылку на коллекцию (или просто ID): ",
        "invalid_id": "Не удалось распознать ID коллекции из ссылки.",
        "fetching_info": "\nПолучение информации о коллекции {id}...",
        "applying_filters": "Применение фильтров из ссылки ({filters}) — загрузка параметров карт...",
        "coll_error": "Коллекция пуста, не найдена или произошла ошибка.",
        "coll_contains": "Коллекция '{name}' содержит {count} мапсетов ({maps} сложностей).",
        "start_dl": "Начать скачивание? (y/n): ",
        "dl_cancelled": "Скачивание отменено.",
        "map_progress": "\nКарта {current} из {total} (ID: {id}):",
        "map_skipped": "Карта {id} уже установлена, пропускаем скачивание.",
        "map_cached": "Карта {id} уже есть в папке downloads, пропускаем скачивание.",
        "dl_complete": "\nСкачивание завершено! Успешно скачано {success} из {total} карт (пропущено {skipped}).",
        "dl_failed": "Не удалось скачать {id} с {mirror}. Код: {code}",
        "dl_invalid_zip": "Скачанный файл {id} с {mirror} повреждён или не является .osz архивом.",
        "dl_error": "Ошибка при скачивании {id} с {mirror}: {error}",
        "dl_all_failed": "❌ Не удалось скачать мапсет {id} ни с одного из доступных зеркал.",
        "found_osu": "\nНайдена папка osu! Songs:",
        "moving_files": "Автоматическое перемещение файлов...",
        "move_error": "Ошибка при перемещении {file}: {error}",
        "install_success": "✅ Успешно установлено {count} карт!",
        "press_f5": "Теперь просто зайди в osu! и нажми F5 в меню выбора песен, чтобы игра их подгрузила.",
        "launch_osu": "\nХочешь запустить osu! прямо сейчас? (y/n): ",
        "launching": "Запуск игры...",
        "launch_fail": "Не удалось запустить игру:",
        "exit_msg": "Выход из программы. Приятной игры!",
        "ask_collection": "Хочешь автоматически создать в игре коллекцию '{name}' для этих карт? (y/n): ",
        "close_osu_warning": "\n⚠️ ВНИМАНИЕ: Игра osu! сейчас запущена! Изменение базы данных коллекций при запущенной игре приведет к потере данных.",
        "close_osu_prompt": "Пожалуйста, закрой osu! и нажми Enter, чтобы продолжить...",
        "calc_hashes": "Извлечение хэшей нужных сложностей для коллекции...",
        "collection_created": "✅ Добавлено {count} сложностей в коллекцию '{name}'!",
        "osu_path_prompt": "\nНе удалось автоматически найти папку osu!. Введите полный путь к папке osu! (или 'n' для отмены): ",
        "osu_path_invalid": "Неверный путь или внутри нет папки 'Songs'. Попробуйте снова.",
    },
}

_current_lang = "en"


def set_language(lang: str) -> None:
    """Set active UI language ('en' or 'ru')."""
    global _current_lang
    _current_lang = lang if lang in TEXTS else "en"


def get_language() -> str:
    """Return active UI language code."""
    return _current_lang


def _(key: str, **kwargs) -> str:
    """Translate a message key using the active language."""
    text = TEXTS.get(_current_lang, TEXTS["en"]).get(key, key)
    if kwargs:
        return text.format(**kwargs)
    return text
