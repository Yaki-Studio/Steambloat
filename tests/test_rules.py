"""Tests for save-protection and bloat classification rules."""

from steambloat.rules import SafetyLevel, classify_path, is_ignored_common_dir


def test_gmod_addons_are_review_and_saves_are_protected() -> None:
    assert classify_path("garrysmod/addons", is_dir=True, game_folder_name="GarrysMod") == SafetyLevel.REVIEW
    assert classify_path("garrysmod/download", is_dir=True, game_folder_name="GarrysMod") == SafetyLevel.REVIEW
    assert classify_path("garrysmod/cache", is_dir=True, game_folder_name="GarrysMod") == SafetyLevel.REVIEW

    assert classify_path("garrysmod/saves", is_dir=True, game_folder_name="GarrysMod") == SafetyLevel.PROTECTED
    assert classify_path("garrysmod/dupes", is_dir=True, game_folder_name="GarrysMod") == SafetyLevel.PROTECTED
    assert classify_path("garrysmod/demos", is_dir=True, game_folder_name="GarrysMod") == SafetyLevel.PROTECTED
    assert classify_path("garrysmod/cfg/autoexec.cfg", is_dir=False, game_folder_name="GarrysMod") == SafetyLevel.PROTECTED


def test_generic_save_extensions_and_dirs_protected() -> None:
    assert classify_path("player.sav", is_dir=False, game_folder_name="SomeIndieGame") == SafetyLevel.PROTECTED
    assert classify_path("SavedGames", is_dir=True, game_folder_name="SomeIndieGame") == SafetyLevel.PROTECTED
    assert classify_path("Config/keybinds.ini", is_dir=False, game_folder_name="OlderGame") == SafetyLevel.PROTECTED
    assert classify_path("slots", is_dir=True, game_folder_name="OlderGame") == SafetyLevel.PROTECTED
    assert classify_path("settings.cfg", is_dir=False, game_folder_name="OlderGame") == SafetyLevel.PROTECTED
    assert classify_path("BepInEx/plugins/mod.dll", is_dir=False, game_folder_name="Valheim") == SafetyLevel.REVIEW
    assert classify_path("readme.txt", is_dir=False, game_folder_name="SomeIndieGame") == SafetyLevel.REVIEW


def test_ignored_steam_common_dirs() -> None:
    assert is_ignored_common_dir("Steamworks Shared") is True
    assert is_ignored_common_dir("Proton 9.0") is True
    assert is_ignored_common_dir("GarrysMod") is False
