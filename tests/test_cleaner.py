"""Tests for safe cleanup and protected-item enforcement."""

from pathlib import Path

from steambloat.cleaner import clean_items, format_bytes
from steambloat.rules import SafetyLevel
from steambloat.scanner import BloatItem


def test_clean_refuses_protected_even_if_marked_selected(tmp_path: Path) -> None:
    save_dir = tmp_path / "saves"
    save_dir.mkdir()
    save_file = save_dir / "slot1.sav"
    save_file.write_bytes(b"save")

    addons_dir = tmp_path / "addons"
    addons_dir.mkdir()
    (addons_dir / "mod.gma").write_bytes(b"moddata")

    protected_item = BloatItem(
        path=save_dir,
        library_path=tmp_path,
        category="Protected Save/Config",
        game_name="GarrysMod",
        appid=None,
        size_bytes=4,
        file_count=1,
        safety=SafetyLevel.PROTECTED,
        reason="Save folder",
        selected=False,
    )
    # Force-set selected=True to test the hard safety guard in clean_items
    protected_item.selected = True

    bloat_item = BloatItem(
        path=addons_dir,
        library_path=tmp_path,
        category="Addons / Cache",
        game_name="GarrysMod",
        appid=None,
        size_bytes=7,
        file_count=1,
        safety=SafetyLevel.REVIEW,
        reason="Leftover addons",
        selected=True,
    )

    result = clean_items([protected_item, bloat_item], dry_run=False, permanent=True)

    assert len(result.skipped_protected) == 1
    assert save_dir.exists()
    assert save_file.exists()
    assert len(result.removed) == 1
    assert not addons_dir.exists()
    assert result.bytes_freed == 7


def test_clean_allows_protected_only_when_explicit(tmp_path: Path) -> None:
    save_dir = tmp_path / "saves"
    save_dir.mkdir()
    (save_dir / "slot1.sav").write_bytes(b"save")

    protected_item = BloatItem(
        path=save_dir,
        library_path=tmp_path,
        category="Protected Save/Config",
        game_name="GarrysMod",
        appid=None,
        size_bytes=4,
        file_count=1,
        safety=SafetyLevel.PROTECTED,
        reason="Save folder",
        selected=False,
    )
    protected_item.selected = True

    result = clean_items([protected_item], dry_run=False, permanent=True, allow_protected=True)
    assert len(result.skipped_protected) == 0
    assert len(result.removed) == 1
    assert not save_dir.exists()


def test_format_bytes() -> None:
    assert format_bytes(512) == "512 B"
    assert format_bytes(1024) == "1.00 KB"
    assert format_bytes(27 * 1024 * 1024 * 1024) == "27.00 GB"
