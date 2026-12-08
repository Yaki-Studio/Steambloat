"""Tests for the VDF/ACF parser."""

import pytest

from steambloat import vdf


def test_parse_libraryfolders_with_escaped_windows_paths() -> None:
    raw = r'''
    // Steam library folders
    "libraryfolders"
    {
        "0"
        {
            "path"      "C:\\Program Files (x86)\\Steam"
            "label"     ""
            "apps"
            {
                "4000"  "123456789"
            }
        }
        "1"
        {
            "path"      "D:\\SteamLibrary"
        }
    }
    '''
    parsed = vdf.loads(raw)
    folders = vdf.get_ci(parsed, "libraryfolders")
    assert folders["0"]["path"] == r"C:\Program Files (x86)\Steam"
    assert folders["1"]["path"] == r"D:\SteamLibrary"
    assert folders["0"]["apps"]["4000"] == "123456789"


def test_parse_appmanifest_case_insensitive_lookup() -> None:
    raw = '''
    "AppState"
    {
        "appid"         "4000"
        "name"          "Garry's Mod"
        "installdir"    "GarrysMod"
        "StateFlags"    "4"
    }
    '''
    parsed = vdf.loads(raw)
    app_state = vdf.get_ci(parsed, "appstate")
    assert vdf.get_ci(app_state, "AppID") == "4000"
    assert vdf.get_ci(app_state, "InstallDir") == "GarrysMod"


def test_unterminated_string_raises() -> None:
    with pytest.raises(vdf.VDFParseError):
        vdf.loads('"key" "unterminated')
