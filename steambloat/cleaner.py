"""Safe removal of selected Steambloat items (Recycle Bin by default)."""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from send2trash import send2trash

from .rules import SafetyLevel
from .scanner import BloatItem


@dataclass
class CleanError:
    path: Path
    error: str


@dataclass
class CleanResult:
    dry_run: bool
    permanent: bool
    removed: list[BloatItem] = field(default_factory=list)
    skipped_protected: list[BloatItem] = field(default_factory=list)
    errors: list[CleanError] = field(default_factory=list)

    @property
    def bytes_freed(self) -> int:
        return sum(i.size_bytes for i in self.removed)


def format_bytes(num_bytes: int) -> str:
    """Format a byte count into human-readable units."""
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(value)} B"
            return f"{value:.2f} {unit}"
        value /= 1024.0
    return f"{num_bytes} B"


def clean_items(
    items: Iterable[BloatItem],
    dry_run: bool = True,
    permanent: bool = False,
    allow_protected: bool = False,
) -> CleanResult:
    """Remove selected items by moving them to Recycle Bin (or permanently if requested).

    Safety guard: PROTECTED items are refused unless `allow_protected=True` is explicitly passed.
    """
    result = CleanResult(dry_run=dry_run, permanent=permanent)

    for item in items:
        if not item.selected:
            continue

        if item.safety == SafetyLevel.PROTECTED and not allow_protected:
            result.skipped_protected.append(item)
            continue

        if dry_run:
            result.removed.append(item)
            continue

        try:
            if not item.path.exists():
                result.errors.append(CleanError(path=item.path, error="Path no longer exists"))
                continue

            if permanent:
                if item.path.is_dir() and not item.path.is_symlink():
                    shutil.rmtree(item.path)
                else:
                    item.path.unlink()
            else:
                send2trash(str(item.path))

            result.removed.append(item)
        except Exception as exc:  # noqa: BLE001
            result.errors.append(CleanError(path=item.path, error=str(exc)))

    return result
