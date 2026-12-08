"""Command-line interface for Steambloat."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .appnames import AppNameResolver
from .cleaner import clean_items, format_bytes
from .steam_locator import discover_libraries, find_steam_root, load_installed_apps
from .scanner import scan_libraries
from .ui import console, render_clean_result, render_header, render_items_table, run_interactive


BANNER = r"""
  ____  _                       _     _             _
 / ___|| |_ ___  __ _ _ __ ___ | |__ | | ___   __ _| |_
 \___ \| __/ _ \/ _` | '_ ` _ \| '_ \| |/ _ \ / _` | __|
  ___) | ||  __/ (_| | | | | | | |_) | | (_) | (_| | |_
 |____/ \__\___|\__,_|_| |_| |_|_.__/|_|\___/ \__,_|\__|
"""


def _print_startup_banner() -> None:
    print(BANNER.strip("\n"))
    print("  Starting Steambloat — Steam Leftover & Addon Cleaner")
    print("  Read-only scan first • Saves protected • Moves removed items to Recycle Bin\n")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="steambloat",
        description="Safely find and clean leftover addons, workshop mods, and caches from uninstalled Steam games without touching your saves.",
    )
    parser.add_argument(
        "--steam-path",
        type=Path,
        default=None,
        help="Path to main Steam installation (auto-detected if omitted).",
    )
    parser.add_argument(
        "--library",
        type=Path,
        action="append",
        default=[],
        help="Additional Steam library folder(s) to scan (can be passed multiple times).",
    )
    parser.add_argument(
        "--scan",
        action="store_true",
        help="Run a non-interactive dry-run scan and exit.",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Clean all SAFE_BLOAT items non-interactively (moves to Recycle Bin unless --permanent is set).",
    )
    parser.add_argument(
        "--permanent",
        action="store_true",
        help="Permanently delete instead of moving to Recycle Bin (use with caution).",
    )
    parser.add_argument(
        "--fetch-names",
        action="store_true",
        help="Look up unknown Steam AppIDs via the Steam Store API.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Show all items in --scan output instead of just the top 40 largest.",
    )
    parser.add_argument(
        "--tui",
        "--cli",
        action="store_true",
        help="Run in interactive terminal mode instead of launching the desktop GUI.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    # Default to Desktop GUI unless --scan, --clean, or --tui/--cli is passed
    if not args.scan and not args.clean and not args.tui:
        _print_startup_banner()
        from .gui import launch_gui

        return launch_gui(
            steam_path=args.steam_path,
            extra_libraries=args.library,
            fetch_names=args.fetch_names,
        )

    steam_root = args.steam_path if args.steam_path else find_steam_root()
    libraries = discover_libraries(steam_root=steam_root, extra_libraries=args.library)

    if not libraries:
        console.print(
            "[bold red]Could not find any Steam libraries.[/bold red]\n"
            "Pass [bold]--steam-path[/bold] or [bold]--library[/bold] pointing to your Steam folder."
        )
        return 1

    installed_apps = load_installed_apps(libraries)
    installed_names = {app.appid: app.name for app in installed_apps}
    cache_path = Path.home() / ".steambloat_cache.json"
    resolver = AppNameResolver(
        installed_names=installed_names,
        cache_path=cache_path,
        allow_network=args.fetch_names,
    )

    report = scan_libraries(libraries, installed_apps, resolver=resolver)

    if args.scan:
        render_header(report)
        non_empty = [i for i in report.items if i.size_bytes > 0]
        if non_empty:
            console.print()
            to_show = non_empty if args.all else non_empty[:40]
            render_items_table(to_show)
            if not args.all and len(non_empty) > 40:
                console.print(
                    f"[dim]Showing top 40 of {len(non_empty)} non-empty items. "
                    "Pass --all to show everything, or run without --scan for interactive mode.[/dim]"
                )
        else:
            console.print("\n[bold green]No leftover bloat found![/bold green]")
        return 0

    if args.clean:
        render_header(report)
        if not report.review_items:
            console.print("\n[bold green]No leftover items to clean.[/bold green]")
            return 0
        for item in report.review_items:
            item.selected = True
        console.print(
            f"\nCleaning {len(report.review_items)} reviewable item(s) "
            f"({format_bytes(report.total_review_bytes)})..."
        )
        result = clean_items(report.items, dry_run=False, permanent=args.permanent)
        render_clean_result(result)
        return 0 if not result.errors else 1

    return run_interactive(report, permanent=args.permanent)


if __name__ == "__main__":
    sys.exit(main())
