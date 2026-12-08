# Steambloat

[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

**Find and clean leftover addons, Steam Workshop mods, and caches from uninstalled Steam games — without accidentally wiping your saves.**

When you uninstall a game in Steam, Steam only removes files it originally tracked in its depot manifest. Gigabytes of user-downloaded addons, Workshop mods, mod-manager folders, download caches, and shader caches are often left behind (for example, 27 GB of Garry's Mod addons sitting in `steamapps/common/GarrysMod/`).

Steambloat scans every Steam library on your system, checks what is currently installed via `appmanifest_*.acf`, separates leftover files from protected saves and configs, and lets you review and move unwanted bloat to the Recycle Bin.

---

## Features

- **Multi-Library Auto-Discovery**: Automatically locates your main Steam installation (via Windows Registry / OS defaults) and parses `libraryfolders.vdf` to scan all drives. You can also add custom library folders in the GUI or via `--library`.
- **Save-First Protection (`Protected`)**:
  - Never touches `Steam/userdata/` (cloud saves, screenshots, controller configs).
  - Detects and locks save folders (`save`, `saves`, `SavedGames`, `SAVE`, `dupes`, `demos`, `worlds`, `profiles`, `cfg`, `config`, `settings`, `slot`, etc.), save/config extensions (`.sav`, `.save`, `.srm`, `.sl2`, `.ess`, `.cfg`, `.ini`, etc.), and common config filenames.
  - Protected items stay `LOCK`ed on **Needs Review**, **Over 500 MB**, and **All**. If you *intentionally* want to remove protected files, you can only do so from the **Protected** tab, which requires an explicit warning confirmation every time.
- **Desktop GUI**:
  - **Needs Review**: All non-protected leftovers grouped by game, unselected by default so you choose what to remove.
  - **Over 500 MB**: Surfaces any item `>= 500 MB` so you can spot the biggest space hogs immediately.
  - **Protected**: Inspect (or explicitly remove with a warning) locked save and config folders.
  - **Installed Games**: Lists installed Steam games sorted by size. Click **Uninstall with Steam** to launch Steam's uninstaller (`steam://uninstall/<appid>`); once Steam finishes, Steambloat automatically scans that game's folders for leftovers (Revo-style).
  - **All**: Unified view of both leftover items and installed games.
  - **Size Color-Coding & Highlights**: `< 100 MB` (green), `100 MB–1 GB` (orange), `>= 1 GB` (red), persistent highlight on checked rows, sortable **Game / Status / Size / Location** columns, and a live footer counter (`Selected: X games, Y items (Z GB)`).
  - **Right-Click Context Menu**: Select/deselect games or folders, expand/collapse, uninstall with Steam, or open any folder in File Explorer.
- **Recycle Bin by Default**: Removed items are sent to your OS Recycle Bin / Trash via `send2trash` so you can restore them anytime (use `--permanent` in CLI only if you want permanent deletion).

---

## Quick Start

Requires **Python 3.10+**.

### Windows (Optional Launcher)

1. Clone or download this repository.
2. Double-click `start.bat` (or run `start.bat` from a terminal).

On first run, `start.bat` automatically creates `.venv`, installs dependencies, and launches the Steambloat Desktop GUI.

### Manual Installation (Windows / macOS / Linux)

```bash
git clone https://github.com/Yaki-Studio/steambloat.git
cd steambloat
python -m venv .venv

# Windows:
.venv\Scripts\activate
# macOS / Linux:
# source .venv/bin/activate

pip install -e .
steambloat
```

---

## CLI & Terminal Usage

| Command | Description |
| :--- | :--- |
| `steambloat` | Launch the Desktop GUI (default) |
| `python -m steambloat` | Run as a Python module |
| `steambloat --tui` | Launch the interactive terminal UI |
| `steambloat --scan` | Run a dry-run scan and print the top 40 largest items |
| `steambloat --scan --all` | Dry-run scan showing all non-empty items |
| `steambloat --fetch-names` | Resolve unknown Workshop/cache AppIDs via the Steam Store API |
| `steambloat --steam-path PATH` | Specify a custom main Steam installation path |
| `steambloat --library PATH` | Add an extra Steam library folder to scan (repeatable) |
| `steambloat --clean` | Move all `Needs Review` items to the Recycle Bin non-interactively |
| `steambloat --clean --permanent` | Permanently delete instead of using the Recycle Bin (use with caution) |

---

## Safety Disclaimer

Steambloat isn't perfect and can occasionally misclassify files — especially in older games that store saves or custom data in non-standard folders. Always double-check your selected items before confirming removal. By default, Steambloat leaves everything unselected and sends removed items to your Recycle Bin so you can recover them if needed.

---

## Project Structure

```text
steambloat/
├── steambloat/
│   ├── gui.py            # Tkinter Desktop GUI
│   ├── ui.py             # Rich interactive terminal UI
│   ├── cli.py            # CLI entrypoint and argument parsing
│   ├── scanner.py        # Multi-library & post-uninstall leftover scanner
│   ├── cleaner.py        # Recycle Bin / permanent removal with protected-item guard
│   ├── rules.py          # Save/config protection and addon/cache classification
│   ├── steam_locator.py  # Steam root, libraryfolders.vdf, and appmanifest_*.acf loader
│   ├── appnames.py       # AppID-to-game-name resolver (offline map + optional Store API)
│   ├── vdf.py            # Lightweight Valve Data Format (.vdf / .acf) parser
│   └── assets/           # Application icons (icon.ico, icon.png)
├── tests/                # Pytest suite
├── start.bat             # Optional Windows quick-start launcher
└── pyproject.toml
```

---

## Development & Tests

```bash
pip install -e ".[dev]"
pytest -v
```

## License

MIT — see [LICENSE](LICENSE).
