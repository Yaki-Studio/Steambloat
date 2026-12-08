"""Tests for scanning Steam libraries with installed and uninstalled games."""

from pathlib import Path

from steambloat.rules import SafetyLevel
from steambloat.scanner import scan_libraries
from steambloat.steam_locator import SteamLibrary, load_installed_apps


def _write_file(path: Path, size: int = 1024) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"x" * size)


def test_scan_separates_gmod_addons_from_saves_and_ignores_installed(tmp_path: Path) -> None:
    lib_root = tmp_path / "SteamLibrary"
    sa = lib_root / "steamapps"
    sa.mkdir(parents=True)

    # Installed game: Terraria (105600)
    (sa / "appmanifest_105600.acf").write_text(
        '"AppState"\n{\n  "appid" "105600"\n  "name" "Terraria"\n  "installdir" "Terraria"\n  "StateFlags" "4"\n}\n',
        encoding="utf-8",
    )
    _write_file(sa / "common" / "Terraria" / "Terraria.exe", 2048)
    _write_file(sa / "workshop" / "content" / "105600" / "999" / "pack.zip", 4096)

    # Ignored Steam runtime
    _write_file(sa / "common" / "Steamworks Shared" / "redist.exe", 1024)

    # Uninstalled Garry's Mod (4000) with 27MB mock addons + saves + dupes + workshop + shadercache
    gmod_root = sa / "common" / "GarrysMod" / "garrysmod"
    _write_file(gmod_root / "addons" / "big_map.gma", 50000)
    _write_file(gmod_root / "download" / "server_file.bz2", 12000)
    _write_file(gmod_root / "saves" / "my_build.sav", 2048)
    _write_file(gmod_root / "dupes" / "contraption.dupe", 1024)
    _write_file(sa / "workshop" / "content" / "4000" / "111222" / "addon.gma", 30000)
    _write_file(sa / "shadercache" / "4000" / "pipeline.bin", 5000)

    lib = SteamLibrary(path=lib_root, steamapps_path=sa, is_main=True)
    installed = load_installed_apps([lib])
    report = scan_libraries([lib], installed)

    # Terraria and Steamworks Shared must NOT appear anywhere
    all_paths = [str(i.path) for i in report.items]
    assert not any("Terraria" in p for p in all_paths)
    assert not any("Steamworks Shared" in p for p in all_paths)

    review_paths = {i.path.name for i in report.review_items}
    assert "addons" in review_paths
    assert "download" in review_paths
    assert "4000" in review_paths  # workshop & shadercache

    # Everything starts unselected so the user explicitly reviews before cleaning
    for rev in report.review_items:
        assert rev.safety == SafetyLevel.REVIEW
        assert rev.selected is False

    protected_paths = {i.path.name for i in report.protected_items}
    assert protected_paths == {"saves", "dupes"}

    for prot in report.protected_items:
        assert prot.safety == SafetyLevel.PROTECTED
        assert prot.selected is False

    # Verify Workshop AppID 4000 resolved to Garry's Mod
    workshop_items = [i for i in report.review_items if i.category == "Workshop Content"]
    assert len(workshop_items) == 1
    assert workshop_items[0].game_name == "Garry's Mod"
