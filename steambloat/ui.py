"""Interactive Rich terminal UI for Steambloat."""

from __future__ import annotations

from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.text import Text

from .cleaner import CleanResult, clean_items, format_bytes
from .rules import SafetyLevel
from .scanner import BloatItem, ScanReport

console = Console()


def _short_path(item: BloatItem) -> str:
    """Format item path relative to its Steam library root when possible."""
    try:
        return str(item.path.relative_to(item.library_path))
    except ValueError:
        return str(item.path)


def _safety_badge(safety: SafetyLevel) -> Text:
    if safety == SafetyLevel.REVIEW:
        return Text("REVIEW", style="bold yellow")
    return Text("PROTECTED", style="bold cyan")


def render_header(report: ScanReport) -> None:
    """Display discovered libraries and summary totals."""
    lib_lines = "\n".join(
        f"  • {lib.path}{' (main)' if lib.is_main else ''}"
        for lib in report.libraries
    )
    summary = (
        f"[bold]Steam Libraries ({len(report.libraries)}):[/bold]\n{lib_lines}\n\n"
        f"[bold]Installed Games:[/bold] {len(report.installed_apps)}\n"
        f"[bold yellow]Needs Review:[/bold yellow] {format_bytes(report.total_review_bytes)} "
        f"({len(report.review_items)} items)\n"
        f"[bold cyan]Protected Saves/Configs:[/bold cyan] {format_bytes(report.total_protected_bytes)} "
        f"({len(report.protected_items)} items — locked, never deleted)"
    )
    console.print(
        Panel(
            summary,
            title="[bold]Steambloat[/bold] — Uninstalled Game Leftover Scanner",
            border_style="blue",
            expand=False,
        )
    )


def render_items_table(items: list[BloatItem], start_index: int = 1) -> None:
    """Render discovered items in a numbered Rich table."""
    table = Table(
        box=box.ROUNDED,
        show_lines=False,
        header_style="bold white",
        expand=True,
    )
    table.add_column("#", justify="right", style="dim", width=5)
    table.add_column("Sel", justify="center", width=6)
    table.add_column("Safety", width=11)
    table.add_column("Game", style="bold", max_width=24)
    table.add_column("Category", max_width=22)
    table.add_column("Size", justify="right", style="bold", width=11)
    table.add_column("Path (relative to library)", overflow="fold")

    for idx, item in enumerate(items, start=start_index):
        if item.safety == SafetyLevel.PROTECTED:
            sel_text = Text("LOCK", style="cyan dim")
        elif item.selected:
            sel_text = Text("[x]", style="bold green")
        else:
            sel_text = Text("[ ]", style="dim")

        table.add_row(
            str(idx),
            sel_text,
            _safety_badge(item.safety),
            item.game_name,
            item.category,
            format_bytes(item.size_bytes),
            _short_path(item),
        )

    console.print(table)


def _parse_indices(expr: str, max_idx: int) -> list[int]:
    """Parse expressions like '1,3,5-8' into 0-based indices."""
    indices: list[int] = []
    for part in expr.replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            bounds = part.split("-", 1)
            if bounds[0].isdigit() and bounds[1].isdigit():
                start, end = int(bounds[0]), int(bounds[1])
                if start <= end:
                    for n in range(start, end + 1):
                        if 1 <= n <= max_idx:
                            indices.append(n - 1)
        elif part.isdigit():
            n = int(part)
            if 1 <= n <= max_idx:
                indices.append(n - 1)
    return indices


def render_clean_result(result: CleanResult) -> None:
    """Display the outcome of a dry-run or real clean."""
    mode = "DRY RUN" if result.dry_run else ("PERMANENT DELETE" if result.permanent else "RECYCLE BIN")
    console.print(
        Panel(
            f"[bold]Mode:[/bold] {mode}\n"
            f"[bold green]Items processed:[/bold green] {len(result.removed)}\n"
            f"[bold green]Space {'would be ' if result.dry_run else ''}freed:[/bold green] "
            f"{format_bytes(result.bytes_freed)}\n"
            f"[bold cyan]Protected skipped:[/bold cyan] {len(result.skipped_protected)}\n"
            f"[bold red]Errors:[/bold red] {len(result.errors)}",
            title="Cleanup Summary",
            border_style="green" if not result.errors else "yellow",
            expand=False,
        )
    )
    for err in result.errors:
        console.print(f"[red]Error removing {err.path}:[/red] {err.error}")


def run_interactive(report: ScanReport, permanent: bool = False, page_size: int = 25) -> int:
    """Run the interactive TUI loop for reviewing and cleaning leftovers."""
    render_header(report)

    non_empty = [i for i in report.items if i.size_bytes > 0]
    if not non_empty:
        console.print("\n[bold green]No leftover bloat found! Your Steam libraries are clean.[/bold green]")
        return 0

    page = 0
    total_pages = max(1, (len(non_empty) + page_size - 1) // page_size)

    while True:
        start = page * page_size
        end = min(start + page_size, len(non_empty))
        console.print()
        render_items_table(non_empty[start:end], start_index=start + 1)
        console.print(
            f"[dim]Page {page + 1}/{total_pages} (showing {start + 1}-{end} of {len(non_empty)} non-empty items)[/dim]"
        )

        selected = [i for i in report.items if i.selected and i.safety != SafetyLevel.PROTECTED]
        selected_bytes = sum(i.size_bytes for i in selected)

        console.print(
            f"[bold]Selected:[/bold] {len(selected)} item(s) — "
            f"[bold green]{format_bytes(selected_bytes)}[/bold green]"
        )
        console.print(
            "[dim]Commands: [bold]n[/bold]/[bold]p[/bold] (next/prev page) | [bold]1,3-5[/bold] (toggle) | "
            "[bold]all[/bold] | [bold]none[/bold] | [bold]inspect <#>[/bold] | [bold]clean[/bold] | [bold]quit[/bold][/dim]"
        )

        cmd = Prompt.ask("[bold magenta]steambloat>[/bold magenta]", default="clean").strip()
        low = cmd.lower()

        if low in ("q", "quit", "exit"):
            console.print("[dim]Exited without making changes.[/dim]")
            return 0

        if low in ("n", "next"):
            if page + 1 < total_pages:
                page += 1
            else:
                console.print("[dim]Already on the last page.[/dim]")
            continue

        if low in ("p", "prev"):
            if page > 0:
                page -= 1
            else:
                console.print("[dim]Already on the first page.[/dim]")
            continue

        if low == "all":
            for item in report.items:
                if item.safety == SafetyLevel.REVIEW:
                    item.selected = True
            continue

        if low == "none":
            for item in report.items:
                item.selected = False
            continue

        if low.startswith("inspect "):
            arg = cmd.split(None, 1)[1].strip()
            if arg.isdigit():
                idx = int(arg) - 1
                if 0 <= idx < len(non_empty):
                    it = non_empty[idx]
                    console.print(
                        Panel(
                            f"[bold]Game:[/bold] {it.game_name}\n"
                            f"[bold]Category:[/bold] {it.category}\n"
                            f"[bold]Safety:[/bold] {it.safety.value}\n"
                            f"[bold]Size:[/bold] {format_bytes(it.size_bytes)} ({it.file_count} files)\n"
                            f"[bold]Path:[/bold] {it.path}\n"
                            f"[bold]Reason:[/bold] {it.reason}",
                            title=f"Item #{idx + 1}",
                            border_style="blue",
                        )
                    )
                    Prompt.ask("[dim]Press Enter to continue[/dim]", default="")
            continue

        if low == "clean":
            if not selected:
                console.print("[yellow]No items selected. Nothing to clean.[/yellow]")
                continue

            dest = "PERMANENTLY DELETE" if permanent else "move to Recycle Bin"
            console.print(
                f"\n[bold yellow]Dry-run preview:[/bold yellow] About to {dest} "
                f"[bold]{len(selected)}[/bold] item(s) totaling [bold green]{format_bytes(selected_bytes)}[/bold green].\n"
                "[dim]Note: Steambloat isn't perfect and may misclassify files in older games — please double-check before confirming.[/dim]"
            )
            if Confirm.ask(f"Proceed to {dest}?", default=False):
                result = clean_items(report.items, dry_run=False, permanent=permanent)
                render_clean_result(result)
                return 0 if not result.errors else 1
            console.print("[dim]Cleanup cancelled.[/dim]")
            continue

        # Otherwise treat input as toggle indices (e.g. "1,2,4-6" or "toggle 1,2")
        expr = low.removeprefix("toggle").strip()
        idxs = _parse_indices(expr, len(non_empty))
        if not idxs:
            console.print("[red]Unknown command or invalid item number.[/red]")
            continue

        for idx in idxs:
            item = non_empty[idx]
            if item.safety == SafetyLevel.PROTECTED:
                console.print(f"[cyan]Item #{idx + 1} is PROTECTED (save/config) and cannot be selected.[/cyan]")
            else:
                item.selected = not item.selected
