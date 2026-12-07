import traceback

from downloader.cli import run


def main() -> None:
    """Application entrypoint."""
    run()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("\n" + "=" * 50)
        print("FATAL ERROR / КРИТИЧЕСКАЯ ОШИБКА:")
        traceback.print_exc()
        print("=" * 50)
        input("\nPress Enter to exit / Нажмите Enter для выхода...")
