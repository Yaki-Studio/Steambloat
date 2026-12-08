"""Locate Steam installation, library folders, and installed app manifests."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from . import vdf


@dataclass(frozen=True)
class InstalledApp:
    """Represents an installed Steam game from appmanifest_<appid>.acf."""

    appid: str
    name: str
    installdir: str
    library_path: Path
    manifest_path: Path
    state_flags: int = 0
    size_on_disk: int = 0


@dataclass(frozen=True)
class SteamLibrary:
    """Represents a Steam library root folder (containing steamapps/)."""

    path: Path
    steamapps_path: Path
    is_main: bool = False


def find_steam_root() -> Path | None:
    """Find the main Steam installation directory on the current OS."""
    candidates: list[Path] = []

    if sys.platform.startswith("win"):
        try:
            import winreg

            reg_locations = [
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamExe"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
            ]
            for hive, subkey, value_name in reg_locations:
                try:
                    with winreg.OpenKey(hive, subkey) as key:
                        raw, _ = winreg.QueryValueEx(key, value_name)
                        if raw:
                            p = Path(str(raw))
                            if value_name == "SteamExe" and p.suffix.lower() == ".exe":
                                p = p.parent
                            candidates.append(p)
                except OSError:
                    continue
        except ImportError:
            pass

        prog_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
        prog = os.environ.get("ProgramFiles", r"C:\Program Files")
        candidates.extend(
            [
                Path(prog_x86) / "Steam",
                Path(prog) / "Steam",
                Path(r"C:\Steam"),
            ]
        )
    elif sys.platform == "darwin":
        home = Path.home()
        candidates.append(home / "Library" / "Application Support" / "Steam")
    else:
        home = Path.home()
        candidates.extend(
            [
                home / ".local" / "share" / "Steam",
                home / ".steam" / "steam",
                home / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam",
            ]
        )

    for candidate in candidates:
        if (candidate / "steamapps").is_dir():
            return candidate.resolve()
    return None


def _normalize_library_path(raw_path: Path) -> Path:
    """Resolve a path to the library root (parent of steamapps if steamapps was passed)."""
    p = raw_path.expanduser().resolve()
    if p.name.lower() == "steamapps" and p.is_dir():
        return p.parent
    return p


def discover_libraries(
    steam_root: Path | None = None,
    extra_libraries: Iterable[Path] = (),
) -> list[SteamLibrary]:
    """Discover all Steam library folders from libraryfolders.vdf and extra paths."""
    seen: dict[str, SteamLibrary] = {}

    def add_library(path: Path, is_main: bool = False) -> None:
        lib_root = _normalize_library_path(path)
        steamapps = lib_root / "steamapps"
        if not steamapps.is_dir():
            return
        key = os.path.normcase(str(lib_root))
        if key not in seen:
            seen[key] = SteamLibrary(path=lib_root, steamapps_path=steamapps, is_main=is_main)

    if steam_root is None:
        steam_root = find_steam_root()

    if steam_root is not None:
        add_library(steam_root, is_main=True)
        vdf_path = steam_root / "steamapps" / "libraryfolders.vdf"
        if not vdf_path.is_file():
            vdf_path = steam_root / "config" / "libraryfolders.vdf"
        if vdf_path.is_file():
            try:
                data = vdf.load(vdf_path)
                folders = vdf.get_ci(data, "libraryfolders")
                if isinstance(folders, dict):
                    for key, entry in folders.items():
                        if isinstance(entry, dict):
                            p = vdf.get_ci(entry, "path")
                            if isinstance(p, str) and p.strip():
                                add_library(Path(p))
                        elif isinstance(entry, str) and key.isdigit():
                            add_library(Path(entry))
            except (OSError, vdf.VDFParseError):
                pass

    for extra in extra_libraries:
        add_library(extra)

    return list(seen.values())


def load_installed_apps(libraries: Iterable[SteamLibrary]) -> list[InstalledApp]:
    """Parse all appmanifest_*.acf files across all discovered Steam libraries."""
    apps: list[InstalledApp] = []

    for lib in libraries:
        for manifest in sorted(lib.steamapps_path.glob("appmanifest_*.acf")):
            try:
                data = vdf.load(manifest)
            except (OSError, vdf.VDFParseError):
                continue

            app_state = vdf.get_ci(data, "AppState")
            if not isinstance(app_state, dict):
                continue

            appid = str(vdf.get_ci(app_state, "appid", "")).strip()
            name = str(vdf.get_ci(app_state, "name", "")).strip()
            installdir = str(vdf.get_ci(app_state, "installdir", "")).strip()
            raw_flags = str(vdf.get_ci(app_state, "StateFlags", "0")).strip()
            raw_size = str(vdf.get_ci(app_state, "SizeOnDisk", "0")).strip()

            if not appid:
                stem_id = manifest.stem.replace("appmanifest_", "")
                appid = stem_id

            try:
                state_flags = int(raw_flags)
            except ValueError:
                state_flags = 0

            try:
                size_on_disk = int(raw_size)
            except ValueError:
                size_on_disk = 0

            if appid and installdir:
                apps.append(
                    InstalledApp(
                        appid=appid,
                        name=name or f"App {appid}",
                        installdir=installdir,
                        library_path=lib.path,
                        manifest_path=manifest,
                        state_flags=state_flags,
                        size_on_disk=size_on_disk,
                    )
                )

    return apps
