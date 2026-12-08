"""Resolve Steam AppIDs to human-readable game names."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from pathlib import Path

# Built-in offline map of popular mod/workshop-heavy Steam AppIDs
POPULAR_APP_NAMES: dict[str, str] = {
    "220": "Half-Life 2",
    "240": "Counter-Strike: Source",
    "320": "Half-Life 2: Deathmatch",
    "400": "Portal",
    "440": "Team Fortress 2",
    "500": "Left 4 Dead",
    "550": "Left 4 Dead 2",
    "570": "Dota 2",
    "620": "Portal 2",
    "730": "Counter-Strike 2",
    "4000": "Garry's Mod",
    "8930": "Sid Meier's Civilization V",
    "244210": "Assetto Corsa",
    "252490": "Rust",
    "255710": "Cities: Skylines",
    "268500": "XCOM 2",
    "281990": "Stellaris",
    "289070": "Sid Meier's Civilization VI",
    "294100": "RimWorld",
    "304930": "Unturned",
    "322330": "Don't Starve Together",
    "346110": "ARK: Survival Evolved",
    "377160": "Fallout 4",
    "394360": "Hearts of Iron IV",
    "413150": "Stardew Valley",
    "431960": "Wallpaper Engine",
    "489830": "The Elder Scrolls V: Skyrim Special Edition",
    "548430": "Deep Rock Galactic",
    "582010": "Monster Hunter: World",
    "620980": "Beat Saber",
    "629730": "Blade & Sorcery",
    "632360": "Risk of Rain 2",
    "648800": "Raft",
    "72850": "The Elder Scrolls V: Skyrim",
    "892970": "Valheim",
    "945360": "Among Us",
    "976730": "Halo: The Master Chief Collection",
    "105600": "Terraria",
    "108600": "Project Zomboid",
    "1086940": "Baldur's Gate 3",
    "1145360": "Hades",
    "1172470": "Apex Legends",
    "1245620": "ELDEN RING",
    "1281930": "tModLoader",
    "1366540": "Dyson Sphere Program",
    "1446780": "MONSTER HUNTER RISE",
    "1623730": "Palworld",
    "1938090": "Call of Duty",
    "228980": "Steamworks Common Redistributables",
}


class AppNameResolver:
    """Resolves Steam AppIDs using local manifests, built-in map, and optional Store API."""

    def __init__(
        self,
        installed_names: dict[str, str] | None = None,
        cache_path: Path | None = None,
        allow_network: bool = False,
    ) -> None:
        self._names: dict[str, str] = dict(POPULAR_APP_NAMES)
        if installed_names:
            self._names.update(installed_names)
        self._cache_path = cache_path
        self._allow_network = allow_network
        self._load_cache()

    def _load_cache(self) -> None:
        if self._cache_path and self._cache_path.is_file():
            try:
                data = json.loads(self._cache_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    for k, v in data.items():
                        if isinstance(k, str) and isinstance(v, str) and k not in self._names:
                            self._names[k] = v
            except (OSError, json.JSONDecodeError):
                pass

    def _save_cache(self) -> None:
        if not self._cache_path:
            return
        try:
            self._cache_path.write_text(
                json.dumps(self._names, indent=2, sort_keys=True),
                encoding="utf-8",
            )
        except OSError:
            pass

    def resolve(self, appid: str) -> str | None:
        """Return the game name for an AppID, or None if unknown."""
        if appid in self._names:
            return self._names[appid]

        if not self._allow_network or not appid.isdigit():
            return None

        url = f"https://store.steampowered.com/api/appdetails?appids={appid}&filters=basic"
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "Steambloat/0.1"},
            )
            with urllib.request.urlopen(req, timeout=3.0) as resp:
                payload = json.loads(resp.read().decode("utf-8", errors="replace"))
            entry = payload.get(appid, {})
            if entry.get("success") and isinstance(entry.get("data"), dict):
                name = entry["data"].get("name")
                if isinstance(name, str) and name.strip():
                    self._names[appid] = name.strip()
                    self._save_cache()
                    return self._names[appid]
        except (OSError, urllib.error.URLError, json.JSONDecodeError, TimeoutError):
            pass

        return None
