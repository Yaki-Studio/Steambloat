"""Scan Steam libraries for leftover files from uninstalled games."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from .appnames import AppNameResolver
from .rules import (
    BLOAT_DIR_NAMES,
    BLOAT_EXTENSIONS,
    GAME_SPECIFIC_BLOAT_PATHS,
    SafetyLevel,
    classify_path,
    is_ignored_common_dir,
)
from .steam_locator import InstalledApp, SteamLibrary


@dataclass
class BloatItem:
    """A single discovered leftover folder or file group."""

    path: Path
    library_path: Path
    category: str
    game_name: str
    appid: str | None
    size_bytes: int
    file_count: int
    safety: SafetyLevel
    reason: str
    selected: bool = False

    def __post_init__(self) -> None:
        if self.safety == SafetyLevel.PROTECTED:
            self.selected = False


@dataclass
class ScanReport:
    """Aggregated results of scanning all Steam libraries."""

    libraries: list[SteamLibrary]
    installed_apps: list[InstalledApp]
    items: list[BloatItem] = field(default_factory=list)

    @property
    def review_items(self) -> list[BloatItem]:
        return [i for i in self.items if i.safety == SafetyLevel.REVIEW]

    @property
    def protected_items(self) -> list[BloatItem]:
        return [i for i in self.items if i.safety == SafetyLevel.PROTECTED]

    @property
    def total_review_bytes(self) -> int:
        return sum(i.size_bytes for i in self.review_items)

    @property
    def total_protected_bytes(self) -> int:
        return sum(i.size_bytes for i in self.protected_items)


def _dir_stats(path: Path) -> tuple[int, int]:
    """Return (total_bytes, file_count) for a file or directory without following symlinks."""
    if path.is_symlink():
        return 0, 0
    if path.is_file():
        try:
            return path.stat().st_size, 1
        except OSError:
            return 0, 0

    total_bytes = 0
    file_count = 0
    stack = [path]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_file(follow_symlinks=False):
                            total_bytes += entry.stat(follow_symlinks=False).st_size
                            file_count += 1
                        elif entry.is_dir(follow_symlinks=False):
                            stack.append(Path(entry.path))
                    except OSError:
                        continue
        except OSError:
            continue
    return total_bytes, file_count


def _contains_protected_descendant(root: Path, game_root: Path, game_folder_name: str) -> bool:
    """Check whether any file or folder inside `root` classifies as PROTECTED."""
    stack = [root]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue
                        p = Path(entry.path)
                        rel = p.relative_to(game_root).as_posix()
                        is_dir = entry.is_dir(follow_symlinks=False)
                        if classify_path(rel, is_dir=is_dir, game_folder_name=game_folder_name) == SafetyLevel.PROTECTED:
                            return True
                        if is_dir:
                            stack.append(p)
                    except OSError:
                        continue
        except OSError:
            continue
    return False


def _is_known_addon_or_cache(rel_posix: str, is_dir: bool, game_folder_name: str) -> bool:
    """Return True if the relative path matches a known addon, mod, or cache pattern."""
    norm = rel_posix.strip("/").lower()
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return False
    game_key = game_folder_name.lower().strip()
    for bloat_rel in GAME_SPECIFIC_BLOAT_PATHS.get(game_key, ()):
        if norm == bloat_rel or norm.startswith(bloat_rel + "/"):
            return True
    if any(part in BLOAT_DIR_NAMES for part in parts):
        return True
    if not is_dir and Path(parts[-1]).suffix.lower() in BLOAT_EXTENSIONS:
        return True
    return False


def _scan_common_game_dir(
    game_dir: Path,
    library_path: Path,
    items: list[BloatItem],
) -> None:
    """Walk an uninstalled game's common/<GameFolder> and separate protected saves from reviewable leftovers."""
    game_name = game_dir.name

    def walk_node(node: Path) -> None:
        try:
            entries = sorted(os.scandir(node), key=lambda e: (not e.is_dir(follow_symlinks=False), e.name.lower()))
        except OSError:
            return

        for entry in entries:
            try:
                if entry.is_symlink():
                    continue
                p = Path(entry.path)
                is_dir = entry.is_dir(follow_symlinks=False)
                rel = p.relative_to(game_dir).as_posix()
                safety = classify_path(rel, is_dir=is_dir, game_folder_name=game_name)

                if safety == SafetyLevel.PROTECTED:
                    size_b, count = _dir_stats(p)
                    if size_b > 0 or count > 0:
                        items.append(
                            BloatItem(
                                path=p,
                                library_path=library_path,
                                category="Protected Save/Config",
                                game_name=game_name,
                                appid=None,
                                size_bytes=size_b,
                                file_count=count,
                                safety=SafetyLevel.PROTECTED,
                                reason="Matches save, profile, or user config protection rule",
                                selected=False,
                            )
                        )
                    continue

                if is_dir and _contains_protected_descendant(p, game_dir, game_name):
                    walk_node(p)
                    continue

                size_b, count = _dir_stats(p)
                if size_b > 0:
                    is_addon = _is_known_addon_or_cache(rel, is_dir=is_dir, game_folder_name=game_name)
                    category = "Addons / Cache" if is_addon else "Leftover Files"
                    reason = (
                        f"Addon, mod, or cache folder in uninstalled '{game_name}'"
                        if is_addon
                        else f"Leftover {'folder' if is_dir else 'file'} in uninstalled '{game_name}'"
                    )
                    items.append(
                        BloatItem(
                            path=p,
                            library_path=library_path,
                            category=category,
                            game_name=game_name,
                            appid=None,
                            size_bytes=size_b,
                            file_count=count,
                            safety=SafetyLevel.REVIEW,
                            reason=reason,
                            selected=False,
                        )
                    )
            except OSError:
                continue

    walk_node(game_dir)


def scan_libraries(
    libraries: Iterable[SteamLibrary],
    installed_apps: Iterable[InstalledApp],
    resolver: AppNameResolver | None = None,
) -> ScanReport:
    """Scan all provided Steam libraries for uninstalled game leftovers."""
    libs = list(libraries)
    apps = list(installed_apps)

    installed_appids = {app.appid for app in apps}
    installed_installdirs = {app.installdir.lower() for app in apps}

    if resolver is None:
        resolver = AppNameResolver(
            installed_names={app.appid: app.name for app in apps}
        )

    items: list[BloatItem] = []

    for lib in libs:
        sa = lib.steamapps_path

        # 1. Workshop content, downloads, and temp
        workshop_specs = [
            (sa / "workshop" / "content", "Workshop Content", "Orphaned Steam Workshop mods for uninstalled game"),
            (sa / "workshop" / "downloads", "Workshop Downloads", "Orphaned Steam Workshop download cache"),
            (sa / "workshop" / "temp", "Workshop Temp", "Orphaned Steam Workshop temporary files"),
        ]
        for base_dir, category, reason in workshop_specs:
            if not base_dir.is_dir():
                continue
            try:
                for entry in sorted(base_dir.iterdir(), key=lambda p: p.name):
                    if not entry.is_dir() or entry.is_symlink():
                        continue
                    appid = entry.name
                    if not appid.isdigit() or appid in installed_appids:
                        continue
                    size_b, count = _dir_stats(entry)
                    if size_b == 0 and count == 0:
                        continue
                    game_name = resolver.resolve(appid) or f"AppID {appid}"
                    items.append(
                        BloatItem(
                            path=entry,
                            library_path=lib.path,
                            category=category,
                            game_name=game_name,
                            appid=appid,
                            size_bytes=size_b,
                            file_count=count,
                            safety=SafetyLevel.REVIEW,
                            reason=reason,
                            selected=False,
                        )
                    )
            except OSError:
                continue

        # 2. Shader cache & leftover downloading/temp folders
        appid_specs = [
            (sa / "shadercache", "Shader Cache", "Orphaned shader cache for uninstalled game"),
            (sa / "downloading", "Partial Download", "Leftover download staging folder for uninstalled game"),
            (sa / "temp", "Steam Temp", "Leftover temp folder for uninstalled game"),
        ]
        for base_dir, category, reason in appid_specs:
            if not base_dir.is_dir():
                continue
            try:
                for entry in sorted(base_dir.iterdir(), key=lambda p: p.name):
                    if not entry.is_dir() or entry.is_symlink():
                        continue
                    appid = entry.name
                    if not appid.isdigit() or appid in installed_appids:
                        continue
                    size_b, count = _dir_stats(entry)
                    if size_b == 0 and count == 0:
                        continue
                    game_name = resolver.resolve(appid) or f"AppID {appid}"
                    items.append(
                        BloatItem(
                            path=entry,
                            library_path=lib.path,
                            category=category,
                            game_name=game_name,
                            appid=appid,
                            size_bytes=size_b,
                            file_count=count,
                            safety=SafetyLevel.REVIEW,
                            reason=reason,
                            selected=False,
                        )
                    )
            except OSError:
                continue

        # 3. Uninstalled game folders in steamapps/common/
        common_dir = sa / "common"
        if common_dir.is_dir():
            try:
                for entry in sorted(common_dir.iterdir(), key=lambda p: p.name.lower()):
                    if not entry.is_dir() or entry.is_symlink():
                        continue
                    if is_ignored_common_dir(entry.name):
                        continue
                    if entry.name.lower() in installed_installdirs:
                        continue
                    _scan_common_game_dir(entry, lib.path, items)
            except OSError:
                continue

    items.sort(key=lambda i: i.size_bytes, reverse=True)
    return ScanReport(libraries=libs, installed_apps=apps, items=items)


def scan_game_leftovers(
    app: InstalledApp,
    libraries: Iterable[SteamLibrary],
) -> list[BloatItem]:
    """Quickly scan for leftover files belonging to a specific newly-uninstalled game."""
    items: list[BloatItem] = []

    for lib in libraries:
        sa = lib.steamapps_path

        appid_checks = [
            (sa / "workshop" / "content" / app.appid, "Workshop Content", "Orphaned Steam Workshop mods for uninstalled game"),
            (sa / "workshop" / "downloads" / app.appid, "Workshop Downloads", "Orphaned Steam Workshop download cache"),
            (sa / "workshop" / "temp" / app.appid, "Workshop Temp", "Orphaned Steam Workshop temporary files"),
            (sa / "shadercache" / app.appid, "Shader Cache", "Orphaned shader cache for uninstalled game"),
            (sa / "downloading" / app.appid, "Partial Download", "Leftover download staging folder for uninstalled game"),
            (sa / "temp" / app.appid, "Steam Temp", "Leftover temp folder for uninstalled game"),
        ]
        for target_dir, category, reason in appid_checks:
            if not target_dir.is_dir() or target_dir.is_symlink():
                continue
            size_b, count = _dir_stats(target_dir)
            if size_b == 0 and count == 0:
                continue
            items.append(
                BloatItem(
                    path=target_dir,
                    library_path=lib.path,
                    category=category,
                    game_name=app.name,
                    appid=app.appid,
                    size_bytes=size_b,
                    file_count=count,
                    safety=SafetyLevel.REVIEW,
                    reason=reason,
                    selected=False,
                )
            )

        common_target = sa / "common" / app.installdir
        if common_target.is_dir() and not common_target.is_symlink():
            _scan_common_game_dir(common_target, lib.path, items)

    items.sort(key=lambda i: i.size_bytes, reverse=True)
    return items
