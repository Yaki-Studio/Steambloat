"""Classification rules for Steam leftovers: bloat/addons vs protected saves."""

from __future__ import annotations

from enum import Enum
from pathlib import Path


class SafetyLevel(str, Enum):
    """Classification of a discovered leftover item."""

    REVIEW = "review"           # Uninstalled game leftover (addons, workshop, cache, etc.) — user reviews & selects
    PROTECTED = "protected"     # Save files, configs, demos, screenshots — locked, never deleted


# Folders inside steamapps/common/ that belong to Steam itself, not an individual game
IGNORED_COMMON_DIRS: frozenset[str] = frozenset(
    {
        "steamworks shared",
        "steam controller configs",
        "steamvr",
        "proton",
        "steamlinuxruntime",
        "steamlinuxruntime_sniper",
        "steamlinuxruntime_soldier",
    }
)

# Directory names (lowercased) that strongly indicate user saves, profiles, or personal data
PROTECTED_DIR_NAMES: frozenset[str] = frozenset(
    {
        "save",
        "saves",
        "saved",
        "savegame",
        "savedata",
        "save_data",
        "savedgames",
        "saved_games",
        "savegames",
        "save_games",
        "savefiles",
        "slot",
        "slots",
        "checkpoint",
        "checkpoints",
        "campaign",
        "campaigns",
        "profile",
        "profiles",
        "userdata",
        "user_data",
        "screenshots",
        "screenshot",
        "demos",
        "dupes",
        "worlds",
        "players",
        "characters",
        "replays",
        "replay",
        "backup",
        "backups",
        "cloud",
        "saves_backup",
        "cfg",
        "config",
        "configs",
        "settings",
        "options",
        "controls",
        "keybinds",
    }
)

# File extensions (lowercased) that commonly represent save files, configs, or personal recordings
PROTECTED_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".sav",
        ".save",
        ".srm",
        ".mcr",
        ".dsv",
        ".ess",
        ".skse",
        ".fos",
        ".f4se",
        ".co2",
        ".sl2",
        ".wld",
        ".plr",
        ".dem",
        ".replay",
        ".rofl",
        ".cfg",
        ".ini",
        ".conf",
        ".profile",
        ".slot",
        ".bak",
    }
)

# Specific filenames (lowercased) to always protect
PROTECTED_FILE_NAMES: frozenset[str] = frozenset(
    {
        "autoexec.cfg",
        "config.cfg",
        "user.cfg",
        "bindings.cfg",
        "settings.ini",
        "user.ini",
        "options.ini",
        "controls.ini",
        "keybinds.ini",
        "preferences.ini",
        "prefs.ini",
        "video.txt",
        "profile.dat",
        "save.dat",
        "userdata.dat",
        "user.dat",
        "player.dat",
        "options.dat",
        "settings.dat",
        "progress.dat",
        "profile.xml",
        "savegame.xml",
    }
)

# Directory names (lowercased) that are known addon, mod, or cache bloat
BLOAT_DIR_NAMES: frozenset[str] = frozenset(
    {
        "addons",
        "addon",
        "mods",
        "mod",
        "bepinex",
        "melonloader",
        "r2modman",
        "vortex",
        "modorganizer",
        "customlevels",
        "customsongs",
        "download",
        "downloads",
        "downloadlists",
        "cache",
        "caches",
        "shadercache",
        "shader_cache",
        "logs",
        "log",
        "crash",
        "crashes",
        "crash_reports",
        "crashdumps",
        "temp",
        "tmp",
        ".cache",
    }
)

# File extensions (lowercased) that are characteristic of mod/addon packages
BLOAT_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".gma",     # Garry's Mod addons
        ".vpk",     # Source engine addon packs
        ".bsp",     # Source engine maps
        ".nav",     # Source engine navmeshes
        ".esp",     # Bethesda plugins
        ".esm",     # Bethesda masters
        ".esl",     # Bethesda light plugins
        ".ba2",     # Fallout 4 / Starfield archives
        ".bsa",     # Skyrim / Oblivion archives
    }
)

# Game-specific relative paths (lowercased POSIX style) inside common/<GameFolder>/
GAME_SPECIFIC_BLOAT_PATHS: dict[str, tuple[str, ...]] = {
    "garrysmod": (
        "garrysmod/addons",
        "garrysmod/download",
        "garrysmod/downloads",
        "garrysmod/cache",
        "garrysmod/downloadlists",
        "garrysmod/html/cache",
    ),
    "left 4 dead 2": (
        "left4dead2/addons",
        "left4dead2/downloads",
    ),
    "team fortress 2": (
        "tf/download",
        "tf/custom",
    ),
    "counter-strike global offensive": (
        "csgo/maps/workshop",
        "csgo/addons",
    ),
    "skyrim special edition": (
        "data",
    ),
    "fallout 4": (
        "data",
    ),
    "beat saber": (
        "beat saber_data/customlevels",
        "plugins",
    ),
    "blade & sorcery": (
        "bladeandsorcery_data/streamingassets/mods",
    ),
}

GAME_SPECIFIC_PROTECTED_PATHS: dict[str, tuple[str, ...]] = {
    "garrysmod": (
        "garrysmod/saves",
        "garrysmod/dupes",
        "garrysmod/demos",
        "garrysmod/data",
        "garrysmod/cfg/autoexec.cfg",
    ),
    "kenshi": ("save",),
    "factorio": ("saves", "config"),
    "projectzomboid": ("saves",),
    "terraria": ("worlds", "players"),
    "tmodloader": ("worlds", "players"),
}


def is_ignored_common_dir(dir_name: str) -> bool:
    """Return True if this common/ directory is a Steam runtime/shared folder."""
    low = dir_name.lower().strip()
    if low in IGNORED_COMMON_DIRS:
        return True
    if low.startswith(("proton ", "steamlinuxruntime")):
        return True
    return False


def classify_path(rel_posix: str, is_dir: bool, game_folder_name: str) -> SafetyLevel:
    """Classify a relative path inside an uninstalled game's common/ folder."""
    norm = rel_posix.strip("/").lower()
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return SafetyLevel.REVIEW

    leaf = parts[-1]
    game_key = game_folder_name.lower().strip()

    # 1. Game-specific protected paths always win
    for prot_rel in GAME_SPECIFIC_PROTECTED_PATHS.get(game_key, ()):
        if norm == prot_rel or norm.startswith(prot_rel + "/"):
            return SafetyLevel.PROTECTED

    # 2. Generic protected directory names anywhere in the path
    if any(part in PROTECTED_DIR_NAMES for part in parts):
        return SafetyLevel.PROTECTED

    # 3. Protected file names or extensions
    if not is_dir:
        if leaf in PROTECTED_FILE_NAMES:
            return SafetyLevel.PROTECTED
        suffix = Path(leaf).suffix.lower()
        if suffix in PROTECTED_EXTENSIONS:
            return SafetyLevel.PROTECTED

    # 4. Game-specific known addon/bloat paths
    for bloat_rel in GAME_SPECIFIC_BLOAT_PATHS.get(game_key, ()):
        if norm == bloat_rel or norm.startswith(bloat_rel + "/"):
            return SafetyLevel.REVIEW

    # 5. Generic known addon/bloat directories
    if any(part in BLOAT_DIR_NAMES for part in parts):
        return SafetyLevel.REVIEW

    # 6. Known mod/addon file extensions
    if not is_dir:
        suffix = Path(leaf).suffix.lower()
        if suffix in BLOAT_EXTENSIONS:
            return SafetyLevel.REVIEW

    return SafetyLevel.REVIEW
