"""Desktop GUI for Steambloat using built-in Tkinter."""

from __future__ import annotations

import ctypes
import os
import subprocess
import sys
import threading
import time
import tkinter as tk
from collections import defaultdict
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .appnames import AppNameResolver
from .cleaner import clean_items, format_bytes
from .rules import SafetyLevel
from .scanner import BloatItem, ScanReport, scan_game_leftovers, scan_libraries
from .steam_locator import InstalledApp, discover_libraries, find_steam_root, load_installed_apps

# Clean, restrained dark slate palette
BG_MAIN = "#1e1e1e"
BG_SURFACE = "#252526"
BG_CONTROL = "#2d2d30"
BG_HOVER = "#3e3e42"
BG_CHECKED = "#3d2226"      # Subtle dark crimson highlight for items marked for removal
BG_PARTIAL = "#382e1e"      # Subtle dark amber highlight for partially selected games
BORDER = "#3c3c3c"
FG_PRIMARY = "#d4d4d4"
FG_MUTED = "#8c8c8c"
ACCENT = "#0e639c"
ACCENT_HOVER = "#1177bb"
FG_PROTECTED = "#4ec9b0"
FG_SIZE_SMALL = "#73c991"    # < 100 MB
FG_SIZE_MEDIUM = "#e59866"   # 100 MB .. < 1 GB
FG_SIZE_LARGE = "#e06c75"    # >= 1 GB

MB = 1024 * 1024
GB = 1024 * MB


class SteambloatGUI(tk.Tk):
    """Game-grouped desktop explorer for reviewing and cleaning Steam leftovers."""

    def __init__(
        self,
        steam_path: Path | None = None,
        extra_libraries: list[Path] | None = None,
        fetch_names: bool = False,
    ) -> None:
        if sys.platform.startswith("win"):
            try:
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Steambloat.App")
            except Exception:  # noqa: BLE001
                pass
        super().__init__()
        self.title("Steambloat")
        self.geometry("1100x680")
        self.minsize(860, 520)
        self.configure(bg=BG_MAIN)
        self._apply_window_icon()
        self._apply_dark_titlebar()

        self._steam_path = steam_path
        self._extra_libraries = list(extra_libraries or [])
        self._fetch_names_var = tk.BooleanVar(value=fetch_names)
        self._filter_var = tk.StringVar(value="review")
        self._search_var = tk.StringVar(value="")
        self._search_var.trace_add("write", lambda *_: self._refresh_tree())

        self._report: ScanReport | None = None
        self._node_item: dict[str, BloatItem] = {}
        self._node_group: dict[str, list[BloatItem]] = {}
        self._node_app: dict[str, InstalledApp] = {}
        self._group_nodes: dict[str, str] = {}
        self._tab_buttons: dict[str, tk.Button] = {}
        self._watch_cancel: threading.Event | None = None
        self._spinner_after_id: str | None = None
        self._spinner_idx = 0
        self._sort_col = "size"
        self._sort_desc = True

        self._setup_styles()
        self._build_layout()
        self.after(80, self.start_scan)

    def _setup_styles(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")

        style.configure("TFrame", background=BG_MAIN)
        style.configure("Surface.TFrame", background=BG_SURFACE)
        style.configure("TLabel", background=BG_MAIN, foreground=FG_PRIMARY, font=("Segoe UI", 9))
        style.configure("Surface.TLabel", background=BG_SURFACE, foreground=FG_PRIMARY, font=("Segoe UI", 9))
        style.configure("Muted.TLabel", background=BG_MAIN, foreground=FG_MUTED, font=("Segoe UI", 9))
        style.configure("SurfaceMuted.TLabel", background=BG_SURFACE, foreground=FG_MUTED, font=("Segoe UI", 9))

        style.configure(
            "TButton",
            background=BG_CONTROL,
            foreground=FG_PRIMARY,
            borderwidth=1,
            relief="flat",
            padding=(10, 5),
            font=("Segoe UI", 9),
        )
        style.map("TButton", background=[("active", BG_HOVER), ("disabled", BG_SURFACE)])

        style.configure(
            "Primary.TButton",
            background=ACCENT,
            foreground="#ffffff",
            borderwidth=0,
            padding=(14, 6),
            font=("Segoe UI", 9, "bold"),
        )
        style.map("Primary.TButton", background=[("active", ACCENT_HOVER), ("disabled", BG_CONTROL)])

        style.configure(
            "TCheckbutton",
            background=BG_SURFACE,
            foreground=FG_PRIMARY,
            font=("Segoe UI", 9),
        )
        style.map("TCheckbutton", background=[("active", BG_SURFACE)])

        style.configure(
            "TCombobox",
            fieldbackground=BG_CONTROL,
            background=BG_CONTROL,
            foreground=FG_PRIMARY,
            arrowcolor=FG_PRIMARY,
            borderwidth=1,
        )

        style.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        style.configure(
            "Treeview",
            background=BG_MAIN,
            foreground=FG_PRIMARY,
            fieldbackground=BG_MAIN,
            borderwidth=0,
            relief="flat",
            rowheight=25,
            font=("Segoe UI", 9),
        )
        style.configure(
            "Treeview.Heading",
            background=BG_SURFACE,
            foreground=FG_PRIMARY,
            borderwidth=0,
            relief="flat",
            lightcolor=BG_SURFACE,
            darkcolor=BG_SURFACE,
            bordercolor=BORDER,
            font=("Segoe UI", 9, "bold"),
            padding=(6, 5),
        )
        style.map("Treeview.Heading", background=[("active", BG_CONTROL)])
        style.map("Treeview", background=[("selected", "#094771")], foreground=[("selected", "#ffffff")])

        style.configure(
            "Vertical.TScrollbar",
            background=BG_CONTROL,
            troughcolor=BG_MAIN,
            bordercolor=BG_MAIN,
            lightcolor=BG_CONTROL,
            darkcolor=BG_CONTROL,
            arrowcolor=FG_MUTED,
            relief="flat",
            borderwidth=0,
        )
        style.map(
            "Vertical.TScrollbar",
            background=[("active", BG_HOVER), ("pressed", ACCENT)],
        )

    def _build_layout(self) -> None:
        # Top toolbar
        toolbar = ttk.Frame(self, style="Surface.TFrame", padding=(12, 8))
        toolbar.pack(fill="x")

        self._rescan_btn = ttk.Button(toolbar, text="Rescan", command=self.start_scan)
        self._rescan_btn.pack(side="left", padx=(0, 6))
        ttk.Button(toolbar, text="Add Library...", command=self._add_library).pack(side="left", padx=(0, 12))

        ttk.Checkbutton(
            toolbar,
            text="Lookup unknown AppIDs online",
            variable=self._fetch_names_var,
        ).pack(side="left")

        # Hairline divider
        tk.Frame(self, height=1, bg=BORDER).pack(fill="x")

        # Tab bar + Filter box on the right
        tab_bar = tk.Frame(self, bg=BG_SURFACE, padx=12)
        tab_bar.pack(fill="x")

        tab_defs = [
            ("review", "Needs Review"),
            ("over500", "Over 500 MB"),
            ("protected", "Protected"),
            ("installed", "Installed Games"),
            ("all", "All"),
        ]
        for key, label in tab_defs:
            btn = tk.Button(
                tab_bar,
                text=label,
                command=lambda k=key: self._select_tab(k),
                bg=BG_SURFACE,
                fg=FG_MUTED,
                activebackground=BG_CONTROL,
                activeforeground="#ffffff",
                relief="flat",
                borderwidth=0,
                padx=14,
                pady=7,
                font=("Segoe UI", 9, "bold"),
                cursor="hand2",
            )
            btn.pack(side="left", padx=(0, 2))
            self._tab_buttons[key] = btn

        self._update_tab_styles()

        search_wrap = tk.Frame(tab_bar, bg=BG_SURFACE)
        search_wrap.pack(side="right", pady=4)
        tk.Label(
            search_wrap,
            text="Filter:",
            bg=BG_SURFACE,
            fg=FG_MUTED,
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(0, 6))
        search_entry = tk.Entry(
            search_wrap,
            textvariable=self._search_var,
            bg=BG_MAIN,
            fg=FG_PRIMARY,
            insertbackground=FG_PRIMARY,
            relief="flat",
            highlightthickness=1,
            highlightbackground=BORDER,
            highlightcolor=ACCENT,
            width=24,
            font=("Segoe UI", 9),
        )
        search_entry.pack(side="left", ipady=3)

        # Hairline divider
        tk.Frame(self, height=1, bg=BORDER).pack(fill="x")

        # Treeview area
        tree_wrap = ttk.Frame(self)
        tree_wrap.pack(fill="both", expand=True)

        columns = ("status", "category", "size", "path")
        self._tree = ttk.Treeview(tree_wrap, columns=columns, show="tree headings", selectmode="browse")

        self._tree.heading("#0", text="Sel / Game", anchor="w", command=lambda: self._sort_by("game"))
        self._tree.heading("status", text="Status", anchor="w", command=lambda: self._sort_by("status"))
        self._tree.heading("category", text="Type", anchor="w")
        self._tree.heading("size", text="Size", anchor="e", command=lambda: self._sort_by("size"))
        self._tree.heading("path", text="Location", anchor="w", command=lambda: self._sort_by("location"))

        self._tree.column("#0", width=270, minwidth=180, anchor="w")
        self._tree.column("status", width=110, anchor="w", stretch=False)
        self._tree.column("category", width=145, anchor="w", stretch=False)
        self._tree.column("size", width=95, anchor="e", stretch=False)
        self._tree.column("path", width=430, anchor="w")

        self._tree.tag_configure("group", font=("Segoe UI", 9, "bold"))
        self._tree.tag_configure("group_small", font=("Segoe UI", 9, "bold"), foreground=FG_SIZE_SMALL)
        self._tree.tag_configure("group_medium", font=("Segoe UI", 9, "bold"), foreground=FG_SIZE_MEDIUM)
        self._tree.tag_configure("group_large", font=("Segoe UI", 9, "bold"), foreground=FG_SIZE_LARGE)
        self._tree.tag_configure("group_protected", font=("Segoe UI", 9, "bold"), foreground=FG_PROTECTED)
        self._tree.tag_configure("protected", foreground=FG_PROTECTED)
        self._tree.tag_configure("review", foreground=FG_PRIMARY)
        self._tree.tag_configure("size_small", foreground=FG_SIZE_SMALL)
        self._tree.tag_configure("size_medium", foreground=FG_SIZE_MEDIUM)
        self._tree.tag_configure("size_large", foreground=FG_SIZE_LARGE)
        self._tree.tag_configure("checked", background=BG_CHECKED)
        self._tree.tag_configure("partial", background=BG_PARTIAL)

        vsb = ttk.Scrollbar(tree_wrap, orient="vertical", command=self._tree.yview)
        self._tree.configure(yscrollcommand=vsb.set)
        self._tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        self._tree.bind("<Button-1>", self._on_tree_click)
        self._tree.bind("<Button-3>", self._on_tree_right_click)
        self._tree.bind("<space>", self._on_tree_space)
        self._tree.bind("<<TreeviewSelect>>", self._on_tree_select)
        self._tree.bind("<Double-1>", self._open_selected_in_explorer)

        # Centered loading overlay over the treeview
        self._loading_overlay = tk.Frame(
            tree_wrap,
            bg=BG_SURFACE,
            highlightthickness=1,
            highlightbackground=BORDER,
            padx=28,
            pady=20,
        )
        self._spinner_lbl = tk.Label(
            self._loading_overlay,
            text="⠋",
            bg=BG_SURFACE,
            fg=ACCENT_HOVER,
            font=("Segoe UI", 22, "bold"),
        )
        self._spinner_lbl.pack()
        self._loading_text_lbl = tk.Label(
            self._loading_overlay,
            text="Loading local Steam libraries...",
            bg=BG_SURFACE,
            fg=FG_PRIMARY,
            font=("Segoe UI", 10),
        )
        self._loading_text_lbl.pack(pady=(6, 0))

        # Hairline divider
        tk.Frame(self, height=1, bg=BORDER).pack(fill="x")

        # Inspector strip
        inspector = ttk.Frame(self, style="Surface.TFrame", padding=(12, 7))
        inspector.pack(fill="x")

        self._inspector_path = ttk.Label(
            inspector,
            text="Select a game or folder to inspect its path and classification.",
            style="Surface.TLabel",
        )
        self._inspector_path.pack(side="left", fill="x", expand=True)

        ttk.Button(inspector, text="Open in Explorer", command=self._open_selected_in_explorer).pack(side="right", padx=(6, 0))
        ttk.Button(inspector, text="Collapse All", command=lambda: self._set_all_open(False)).pack(side="right", padx=(6, 0))
        ttk.Button(inspector, text="Expand All", command=lambda: self._set_all_open(True)).pack(side="right")

        # Hairline divider
        tk.Frame(self, height=1, bg=BORDER).pack(fill="x")

        # Footer bar
        footer = ttk.Frame(self, padding=(12, 8))
        footer.pack(fill="x")

        self._summary_lbl = ttk.Label(footer, text="Scanning...", style="Muted.TLabel")
        self._summary_lbl.pack(side="left")

        right_actions = ttk.Frame(footer)
        right_actions.pack(side="right")
        self._selected_lbl = ttk.Label(right_actions, text="Selected: 0 items (0 B)")
        self._selected_lbl.pack(side="left", padx=(0, 12))
        self._clear_btn = ttk.Button(right_actions, text="Clear Selection", command=self._deselect_all)
        self._clear_btn.pack(side="left", padx=(0, 8))
        self._clean_btn = ttk.Button(
            right_actions,
            text="Move to Recycle Bin",
            style="Primary.TButton",
            command=self._clean_selected,
        )
        self._clean_btn.pack(side="left")

        self._uninstall_btn = ttk.Button(
            right_actions,
            text="Uninstall with Steam",
            style="Primary.TButton",
            command=self._uninstall_selected_game,
        )
        self._cancel_watch_btn = ttk.Button(
            right_actions,
            text="Stop Waiting",
            command=self._cancel_uninstall_watch,
        )

    def _add_library(self) -> None:
        chosen = filedialog.askdirectory(title="Select Steam Library Folder (containing steamapps)")
        if chosen:
            p = Path(chosen)
            if p not in self._extra_libraries:
                self._extra_libraries.append(p)
            self.start_scan()

    def _show_loading(self, message: str = "Scanning local Steam games and leftovers...") -> None:
        self._loading_text_lbl.configure(text=message)
        self._loading_overlay.place(relx=0.5, rely=0.5, anchor="center")
        self._loading_overlay.lift()
        self._tick_spinner()

    def _tick_spinner(self) -> None:
        frames = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")
        self._spinner_lbl.configure(text=frames[self._spinner_idx % len(frames)])
        self._spinner_idx += 1
        self._spinner_after_id = self.after(80, self._tick_spinner)

    def _hide_loading(self) -> None:
        if self._spinner_after_id is not None:
            self.after_cancel(self._spinner_after_id)
            self._spinner_after_id = None
        self._loading_overlay.place_forget()

    def start_scan(self) -> None:
        self._rescan_btn.configure(state="disabled")
        self._clean_btn.configure(state="disabled")
        self._summary_lbl.configure(text="Scanning Steam libraries...")
        self._show_loading("Scanning local Steam games and leftovers...")

        def worker() -> None:
            print("[Steambloat] Detecting Steam libraries...")
            steam_root = self._steam_path if self._steam_path else find_steam_root()
            libs = discover_libraries(steam_root=steam_root, extra_libraries=self._extra_libraries)
            for lib in libs:
                print(f"[Steambloat]   Library: {lib.path}{' (main)' if lib.is_main else ''}")
            apps = load_installed_apps(libs)
            print(f"[Steambloat] Loaded {len(apps)} installed game manifest(s) (protected from removal).")
            print("[Steambloat] Scanning for uninstalled game leftovers & protected saves...")
            resolver = AppNameResolver(
                installed_names={a.appid: a.name for a in apps},
                cache_path=Path.home() / ".steambloat_cache.json",
                allow_network=self._fetch_names_var.get(),
            )
            report = scan_libraries(libs, apps, resolver=resolver)
            print(
                f"[Steambloat] Scan complete: {format_bytes(report.total_review_bytes)} needs review "
                f"({len(report.review_items)} items), {format_bytes(report.total_protected_bytes)} protected "
                f"({len(report.protected_items)} items)."
            )
            self.after(0, lambda: self._on_scan_complete(report))

        threading.Thread(target=worker, daemon=True).start()

    def _on_scan_complete(self, report: ScanReport) -> None:
        self._hide_loading()
        self._report = report
        self._rescan_btn.configure(state="normal")
        self._clean_btn.configure(state="normal")

        self._summary_lbl.configure(
            text=(
                f"{len(report.libraries)} libraries  •  "
                f"{len(report.installed_apps)} installed games  •  "
                f"{format_bytes(report.total_review_bytes)} needs review  •  "
                f"{format_bytes(report.total_protected_bytes)} protected"
            )
        )
        self._update_tab_labels()
        self._refresh_tree()

    def _select_tab(self, key: str) -> None:
        # Never carry selected protected items into other tabs
        if key != "protected" and self._report is not None:
            for item in self._report.items:
                if item.safety == SafetyLevel.PROTECTED:
                    item.selected = False
        self._filter_var.set(key)
        self._update_tab_styles()
        self._update_footer_buttons()
        self._refresh_tree()

    def _update_footer_buttons(self) -> None:
        focused = self._tree.focus()
        is_installed_mode = self._filter_var.get() == "installed" or focused in self._node_app
        if is_installed_mode:
            self._selected_lbl.pack_forget()
            self._clear_btn.pack_forget()
            self._clean_btn.pack_forget()
            self._uninstall_btn.pack(side="left")
        else:
            self._uninstall_btn.pack_forget()
            self._selected_lbl.pack(side="left", padx=(0, 12))
            self._clear_btn.pack(side="left", padx=(0, 8))
            self._clean_btn.pack(side="left")

    def _update_tab_styles(self) -> None:
        active = self._filter_var.get()
        for key, btn in self._tab_buttons.items():
            if key == active:
                btn.configure(bg=BG_MAIN, fg="#ffffff")
            else:
                btn.configure(bg=BG_SURFACE, fg=FG_MUTED)

    def _update_tab_labels(self) -> None:
        if self._report is None:
            return
        threshold = 500 * 1024 * 1024
        over500 = [i for i in self._report.items if i.size_bytes >= threshold]
        over500_bytes = sum(i.size_bytes for i in over500)
        self._tab_buttons["review"].configure(
            text=f"Needs Review ({format_bytes(self._report.total_review_bytes)})"
        )
        self._tab_buttons["over500"].configure(
            text=f"Over 500 MB ({len(over500)} • {format_bytes(over500_bytes)})"
        )
        self._tab_buttons["protected"].configure(
            text=f"Protected ({format_bytes(self._report.total_protected_bytes)})"
        )
        self._tab_buttons["installed"].configure(
            text=f"Installed Games ({len(self._report.installed_apps)})"
        )
        all_bytes = sum(i.size_bytes for i in self._report.items if i.size_bytes > 0) + sum(
            a.size_on_disk for a in self._report.installed_apps
        )
        self._tab_buttons["all"].configure(text=f"All ({format_bytes(all_bytes)})")

    def _group_selection_state(self, group_items: list[BloatItem]) -> str:
        in_protected_tab = self._filter_var.get() == "protected"
        selectable = [
            i for i in group_items if in_protected_tab or i.safety != SafetyLevel.PROTECTED
        ]
        if not selectable:
            return "LOCK"
        checked = sum(1 for i in selectable if i.selected)
        if checked == 0:
            return "[ ]"
        if checked == len(selectable):
            return "[x]"
        return "[-]"

    def _refresh_tree(self) -> None:
        for row_id in self._tree.get_children():
            self._tree.delete(row_id)
        self._node_item.clear()
        self._node_group.clear()
        self._node_app.clear()
        self._group_nodes.clear()

        if self._report is None:
            return

        flt = self._filter_var.get()
        query = self._search_var.get().strip().lower()

        if flt == "installed":
            apps = list(self._report.installed_apps)
            if query:
                apps = [
                    a
                    for a in apps
                    if query in a.name.lower()
                    or query in a.appid
                    or query in a.installdir.lower()
                ]
            if self._sort_col == "game":
                apps.sort(key=lambda a: a.name.lower(), reverse=self._sort_desc)
            elif self._sort_col == "location":
                # Sort largest-to-smallest within each library, then order libraries A->Z (or Z->A)
                apps.sort(key=lambda a: a.size_on_disk, reverse=True)
                apps.sort(key=lambda a: str(a.library_path).lower(), reverse=self._sort_desc)
            else:
                apps.sort(key=lambda a: a.size_on_disk, reverse=self._sort_desc)

            for app in apps:
                game_dir = app.library_path / "steamapps" / "common" / app.installdir
                row_id = self._tree.insert(
                    "",
                    "end",
                    text=app.name,
                    values=(
                        "Installed",
                        f"AppID {app.appid}",
                        format_bytes(app.size_on_disk),
                        str(game_dir),
                    ),
                    tags=("review",),
                )
                self._node_app[row_id] = app
            return

        items = [i for i in self._report.items if i.size_bytes > 0]
        if flt == "review":
            items = [i for i in items if i.safety == SafetyLevel.REVIEW]
        elif flt == "over500":
            threshold = 500 * 1024 * 1024
            items = [i for i in items if i.size_bytes >= threshold]
        elif flt == "protected":
            items = [i for i in items if i.safety == SafetyLevel.PROTECTED]

        if query:
            items = [
                i
                for i in items
                if query in i.game_name.lower()
                or query in i.category.lower()
                or query in str(i.path).lower()
            ]

        grouped: dict[str, list[BloatItem]] = defaultdict(list)
        for item in items:
            grouped[item.game_name].append(item)

        # Build unified entries so "all" can include installed games sorted alongside leftovers
        entries: list[tuple[str, int, str, object]] = []
        for game_name, group_items in grouped.items():
            total_size = sum(i.size_bytes for i in group_items)
            has_rev = any(i.safety == SafetyLevel.REVIEW for i in group_items)
            entries.append(("group", total_size, game_name, group_items))

        if flt == "all":
            apps = list(self._report.installed_apps)
            if query:
                apps = [
                    a
                    for a in apps
                    if query in a.name.lower()
                    or query in a.appid
                    or query in a.installdir.lower()
                ]
            for app in apps:
                entries.append(("app", app.size_on_disk, app.name, app))

        if self._sort_col == "game":
            entries.sort(key=lambda e: e[2].lower(), reverse=self._sort_desc)
        elif self._sort_col == "status":
            entries.sort(key=lambda e: (e[0] == "group", e[2].lower()), reverse=self._sort_desc)
        elif self._sort_col == "location":
            # Keep largest-to-smallest within each drive/library, then order drives/libraries
            entries.sort(key=lambda e: e[1], reverse=True)
            entries.sort(
                key=lambda e: (
                    str(e[3].library_path).lower()  # type: ignore[attr-defined]
                    if e[0] == "app"
                    else (
                        str(e[3][0].library_path).lower()  # type: ignore[index]
                        if len({str(i.library_path).lower() for i in e[3]}) == 1  # type: ignore[attr-defined]
                        else "~" + self._group_location(e[3]).lower()  # type: ignore[arg-type]
                    )
                ),
                reverse=self._sort_desc,
            )
        else:
            entries.sort(key=lambda e: e[1], reverse=self._sort_desc)

        for kind, total_size, game_name, payload in entries:
            if kind == "app":
                app: InstalledApp = payload  # type: ignore[assignment]
                game_dir = app.library_path / "steamapps" / "common" / app.installdir
                row_id = self._tree.insert(
                    "",
                    "end",
                    text=app.name,
                    values=(
                        "Installed",
                        f"AppID {app.appid}",
                        format_bytes(app.size_on_disk),
                        str(game_dir),
                    ),
                    tags=("review",),
                )
                self._node_app[row_id] = app
                continue

            group_items_sorted = sorted(payload, key=lambda i: i.size_bytes, reverse=True)  # type: ignore[arg-type]
            review_cnt = sum(1 for i in group_items_sorted if i.safety == SafetyLevel.REVIEW)
            prot_cnt = sum(1 for i in group_items_sorted if i.safety == SafetyLevel.PROTECTED)

            if review_cnt and prot_cnt:
                status_str = "Review / Locked"
                group_tag = self._size_tier_tag(total_size, is_group=True)
            elif prot_cnt:
                status_str = "Protected"
                group_tag = "group_protected"
            else:
                status_str = "Needs Review"
                group_tag = self._size_tier_tag(total_size, is_group=True)

            sel_str = self._group_selection_state(group_items_sorted)
            summary_cat = f"{len(group_items_sorted)} item{'s' if len(group_items_sorted) != 1 else ''}"
            group_tags = [group_tag]
            if sel_str == "[x]":
                group_tags.append("checked")
            elif sel_str == "[-]":
                group_tags.append("partial")

            group_location = self._group_location(group_items_sorted)

            parent_id = self._tree.insert(
                "",
                "end",
                text=f"{sel_str}  {game_name}",
                values=(status_str, summary_cat, format_bytes(total_size), group_location),
                tags=tuple(group_tags),
                open=False,
            )
            self._node_group[parent_id] = group_items_sorted
            self._group_nodes[game_name] = parent_id

            for item in group_items_sorted:
                if item.safety == SafetyLevel.PROTECTED:
                    if flt == "protected":
                        c_sel = "[x]" if item.selected else "[ ]"
                        c_status = "Protected"
                        c_tags = ("protected", "checked") if item.selected else ("protected",)
                    else:
                        c_sel = "LOCK"
                        c_status = "Protected"
                        c_tags = ("protected",)
                else:
                    c_sel = "[x]" if item.selected else "[ ]"
                    c_status = "Needs Review"
                    size_tag = self._size_tier_tag(item.size_bytes, is_group=False)
                    c_tags = (size_tag, "checked") if item.selected else (size_tag,)

                try:
                    rel_path = str(item.path.relative_to(item.library_path))
                except ValueError:
                    rel_path = str(item.path)

                child_id = self._tree.insert(
                    parent_id,
                    "end",
                    text=f"{c_sel}  {item.path.name}",
                    values=(c_status, item.category, format_bytes(item.size_bytes), rel_path),
                    tags=c_tags,
                )
                self._node_item[child_id] = item

        self._update_selected_summary()

    def _sort_by(self, col: str) -> None:
        if self._sort_col == col:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_col = col
            self._sort_desc = col == "size"
        self._refresh_tree()

    def _set_all_open(self, state: bool) -> None:
        for node_id in self._node_group:
            self._tree.item(node_id, open=state)

    def _on_tree_select(self, _event: tk.Event) -> None:
        focused = self._tree.focus()
        self._update_footer_buttons()
        if focused in self._node_app:
            app = self._node_app[focused]
            game_dir = app.library_path / "steamapps" / "common" / app.installdir
            self._inspector_path.configure(
                text=f"{game_dir}   (AppID {app.appid} — {format_bytes(app.size_on_disk)} on disk)"
            )
        elif focused in self._node_item:
            it = self._node_item[focused]
            self._inspector_path.configure(
                text=f"{it.path}   ({it.file_count} files — {it.reason})"
            )
        elif focused in self._node_group:
            grp = self._node_group[focused]
            total = sum(i.size_bytes for i in grp)
            self._inspector_path.configure(
                text=f"{grp[0].game_name}: {len(grp)} item(s), {format_bytes(total)} total. Expand to inspect individual folders."
            )

    def _set_group_selected(self, row_id: str, selected: bool) -> None:
        grp = self._node_group.get(row_id)
        if not grp:
            return
        in_protected_tab = self._filter_var.get() == "protected"
        selectable = [i for i in grp if in_protected_tab or i.safety != SafetyLevel.PROTECTED]
        if not selectable:
            return
        for i in selectable:
            i.selected = selected
        p_sel = self._group_selection_state(grp)
        self._tree.item(row_id, text=f"{p_sel}  {grp[0].game_name}")
        self._apply_row_highlight_tag(row_id, p_sel)
        for child_id in self._tree.get_children(row_id):
            c_item = self._node_item.get(child_id)
            if c_item and (in_protected_tab or c_item.safety != SafetyLevel.PROTECTED):
                c_sel = "[x]" if c_item.selected else "[ ]"
                self._tree.item(child_id, text=f"{c_sel}  {c_item.path.name}")
                self._apply_row_highlight_tag(child_id, c_sel)
        self._update_selected_summary()

    def _on_tree_right_click(self, event: tk.Event) -> None:
        row_id = self._tree.identify_row(event.y)
        if not row_id:
            return
        self._tree.selection_set(row_id)
        self._tree.focus(row_id)
        self._update_footer_buttons()

        menu = tk.Menu(
            self,
            tearoff=0,
            bg=BG_CONTROL,
            fg=FG_PRIMARY,
            activebackground=ACCENT,
            activeforeground="#ffffff",
            relief="flat",
        )

        in_protected_tab = self._filter_var.get() == "protected"

        if row_id in self._node_app:
            app = self._node_app[row_id]
            menu.add_command(
                label=f"Uninstall '{app.name}' with Steam...",
                command=self._uninstall_selected_game,
            )
            menu.add_separator()
            menu.add_command(label="Open in Explorer", command=self._open_selected_in_explorer)
        elif row_id in self._node_group:
            grp = self._node_group[row_id]
            selectable = [i for i in grp if in_protected_tab or i.safety != SafetyLevel.PROTECTED]
            if selectable:
                menu.add_command(
                    label="Select All for Removal",
                    command=lambda r=row_id: self._set_group_selected(r, True),
                )
                menu.add_command(
                    label="Deselect All",
                    command=lambda r=row_id: self._set_group_selected(r, False),
                )
                menu.add_separator()
            is_open = bool(self._tree.item(row_id, "open"))
            menu.add_command(
                label="Collapse" if is_open else "Expand",
                command=lambda r=row_id, o=is_open: self._tree.item(r, open=not o),
            )
            menu.add_command(label="Open in Explorer", command=self._open_selected_in_explorer)
        elif row_id in self._node_item:
            item = self._node_item[row_id]
            if item.safety == SafetyLevel.PROTECTED and not in_protected_tab:
                menu.add_command(label="Protected (use Protected tab to remove)", state="disabled")
            else:
                lbl = "Deselect" if item.selected else "Select for Removal"
                menu.add_command(label=lbl, command=lambda r=row_id: self._toggle_row(r))
            menu.add_separator()
            menu.add_command(label="Open in Explorer", command=self._open_selected_in_explorer)

        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _apply_row_highlight_tag(self, row_id: str, state: str) -> None:
        base_tags = [t for t in self._tree.item(row_id, "tags") if t not in ("checked", "partial")]
        if state == "[x]":
            base_tags.append("checked")
        elif state == "[-]":
            base_tags.append("partial")
        self._tree.item(row_id, tags=tuple(base_tags))

    def _toggle_row(self, row_id: str) -> None:
        in_protected_tab = self._filter_var.get() == "protected"

        if row_id in self._node_item:
            item = self._node_item[row_id]
            if item.safety == SafetyLevel.PROTECTED and not in_protected_tab:
                self._inspector_path.configure(
                    text=f"Locked: {item.path} is protected (switch to Protected tab to remove)."
                )
                return
            item.selected = not item.selected
            c_sel = "[x]" if item.selected else "[ ]"
            self._tree.item(row_id, text=f"{c_sel}  {item.path.name}")
            self._apply_row_highlight_tag(row_id, c_sel)

            parent_id = self._tree.parent(row_id)
            if parent_id in self._node_group:
                grp = self._node_group[parent_id]
                p_sel = self._group_selection_state(grp)
                self._tree.item(parent_id, text=f"{p_sel}  {grp[0].game_name}")
                self._apply_row_highlight_tag(parent_id, p_sel)
            self._update_selected_summary()

        elif row_id in self._node_group:
            grp = self._node_group[row_id]
            selectable = [
                i for i in grp if in_protected_tab or i.safety != SafetyLevel.PROTECTED
            ]
            if not selectable:
                return
            target_state = not all(i.selected for i in selectable)
            for i in selectable:
                i.selected = target_state

            p_sel = self._group_selection_state(grp)
            self._tree.item(row_id, text=f"{p_sel}  {grp[0].game_name}")
            self._apply_row_highlight_tag(row_id, p_sel)

            for child_id in self._tree.get_children(row_id):
                c_item = self._node_item.get(child_id)
                if c_item and (in_protected_tab or c_item.safety != SafetyLevel.PROTECTED):
                    c_sel = "[x]" if c_item.selected else "[ ]"
                    self._tree.item(child_id, text=f"{c_sel}  {c_item.path.name}")
                    self._apply_row_highlight_tag(child_id, c_sel)
            self._update_selected_summary()

    def _on_tree_space(self, _event: tk.Event) -> str:
        focused = self._tree.focus()
        if focused:
            self._toggle_row(focused)
        return "break"

    def _on_tree_click(self, event: tk.Event) -> None:
        region = self._tree.identify("region", event.x, event.y)
        if region not in ("tree", "cell"):
            return
        row_id = self._tree.identify_row(event.y)
        col = self._tree.identify_column(event.x)
        if not row_id or col != "#0":
            return
        elem = self._tree.identify_element(event.x, event.y)
        if "indicator" in elem:
            return
        self._toggle_row(row_id)

    def _update_selected_summary(self) -> None:
        if self._report is None:
            return
        in_protected_tab = self._filter_var.get() == "protected"
        sel = [
            i
            for i in self._report.items
            if i.selected and (in_protected_tab or i.safety != SafetyLevel.PROTECTED)
        ]
        total = sum(i.size_bytes for i in sel)
        game_count = len({i.game_name for i in sel})
        g_word = "game" if game_count == 1 else "games"
        i_word = "item" if len(sel) == 1 else "items"
        self._selected_lbl.configure(
            text=f"Selected: {game_count} {g_word}, {len(sel)} {i_word} ({format_bytes(total)})"
        )

    def _apply_window_icon(self) -> None:
        assets_dir = Path(__file__).resolve().parent / "assets"
        ico_path = assets_dir / "icon.ico"
        png_path = assets_dir / "icon.png"
        try:
            if sys.platform.startswith("win") and ico_path.is_file():
                self.iconbitmap(default=str(ico_path))
            elif png_path.is_file():
                self._icon_img = tk.PhotoImage(file=str(png_path))
                self.iconphoto(True, self._icon_img)
        except tk.TclError:
            pass

    def _apply_dark_titlebar(self) -> None:
        if not sys.platform.startswith("win"):
            return
        try:
            self.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            value = ctypes.c_int(1)
            # DWMWA_USE_IMMERSIVE_DARK_MODE = 20 (Win 11 / 10 20H1+), fallback 19
            res = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 20, ctypes.byref(value), ctypes.sizeof(value)
            )
            if res != 0:
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, 19, ctypes.byref(value), ctypes.sizeof(value)
                )
        except Exception:  # noqa: BLE001
            pass

    @staticmethod
    def _group_location(group_items: list[BloatItem]) -> str:
        libs = list(dict.fromkeys(str(i.library_path) for i in group_items))
        if len(libs) == 1:
            if len(group_items) == 1:
                return str(group_items[0].path)
            # Find common parent directory within the library
            try:
                common = Path(os.path.commonpath([str(i.path) for i in group_items]))
                return str(common)
            except ValueError:
                return libs[0]
        return "Multiple libraries: " + ", ".join(libs)

    @staticmethod
    def _size_tier_tag(size_bytes: int, is_group: bool = False) -> str:
        prefix = "group_" if is_group else "size_"
        if size_bytes >= GB:
            return f"{prefix}large"
        if size_bytes >= 100 * MB:
            return f"{prefix}medium"
        return f"{prefix}small"

    def _deselect_all(self) -> None:
        if self._report is None:
            return
        for item in self._report.items:
            item.selected = False
        self._refresh_tree()

    def _open_selected_in_explorer(self, _event: tk.Event | None = None) -> None:
        focused = self._tree.focus()
        target: Path | None = None
        if focused in self._node_app:
            app = self._node_app[focused]
            candidate = app.library_path / "steamapps" / "common" / app.installdir
            target = candidate if candidate.exists() else app.library_path
        elif focused in self._node_item:
            it = self._node_item[focused]
            target = it.path if it.path.exists() else it.path.parent
        elif focused in self._node_group:
            grp = self._node_group[focused]
            if grp:
                target = grp[0].path.parent
        if not target:
            return
        if sys.platform.startswith("win"):
            os.startfile(str(target))  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(target)])
        else:
            subprocess.Popen(["xdg-open", str(target)])

    def _uninstall_selected_game(self) -> None:
        if self._report is None:
            return
        focused = self._tree.focus()
        app = self._node_app.get(focused)
        if not app:
            messagebox.showinfo("Steambloat", "Select an installed game in the list first.")
            return

        confirmed = messagebox.askyesno(
            "Uninstall with Steam",
            f"Launch Steam to uninstall '{app.name}' ({format_bytes(app.size_on_disk)})?\n\n"
            "Steambloat will wait for Steam to finish uninstalling and then scan for any leftover addons, "
            "Workshop mods, or caches (while keeping saves protected).",
        )
        if not confirmed:
            return

        url = f"steam://uninstall/{app.appid}"
        print(f"[Steambloat] Launching Steam uninstaller for '{app.name}' ({url})...")
        try:
            if sys.platform.startswith("win"):
                os.startfile(url)  # noqa: S606
            elif sys.platform == "darwin":
                subprocess.Popen(["open", url])
            else:
                subprocess.Popen(["xdg-open", url])
        except OSError as exc:
            messagebox.showerror("Steambloat", f"Could not launch Steam uninstall URL:\n{exc}")
            return

        if self._watch_cancel is not None:
            self._watch_cancel.set()
        cancel_event = threading.Event()
        self._watch_cancel = cancel_event

        self._uninstall_btn.configure(state="disabled")
        self._cancel_watch_btn.pack(side="left", padx=(8, 0))
        self._summary_lbl.configure(
            text=f"Waiting for Steam to finish uninstalling '{app.name}'..."
        )

        libs = list(self._report.libraries)

        def watcher() -> None:
            while not cancel_event.is_set():
                if not app.manifest_path.exists():
                    # Give Steam a brief moment to finish removing tracked files
                    time.sleep(1.5)
                    leftovers = scan_game_leftovers(app, libs)
                    self.after(0, lambda: self._on_uninstall_finished(app, leftovers))
                    return
                cancel_event.wait(1.2)

        threading.Thread(target=watcher, daemon=True).start()

    def _cancel_uninstall_watch(self) -> None:
        if self._watch_cancel is not None:
            self._watch_cancel.set()
            self._watch_cancel = None
        self._cancel_watch_btn.pack_forget()
        self._uninstall_btn.configure(state="normal")
        if self._report is not None:
            self._summary_lbl.configure(
                text=(
                    f"{len(self._report.libraries)} libraries  •  "
                    f"{len(self._report.installed_apps)} installed games  •  "
                    f"{format_bytes(self._report.total_review_bytes)} needs review  •  "
                    f"{format_bytes(self._report.total_protected_bytes)} protected"
                )
            )

    def _on_uninstall_finished(self, app: InstalledApp, leftovers: list[BloatItem]) -> None:
        self._watch_cancel = None
        self._cancel_watch_btn.pack_forget()
        self._uninstall_btn.configure(state="normal")

        review_items = [i for i in leftovers if i.safety == SafetyLevel.REVIEW and i.size_bytes > 0]
        prot_items = [i for i in leftovers if i.safety == SafetyLevel.PROTECTED and i.size_bytes > 0]
        review_bytes = sum(i.size_bytes for i in review_items)
        prot_bytes = sum(i.size_bytes for i in prot_items)

        if not review_items and not prot_items:
            messagebox.showinfo(
                "Uninstall Complete",
                f"Steam finished uninstalling '{app.name}'.\nNo leftover files were found.",
            )
            self.start_scan()
            return

        msg = (
            f"Steam finished uninstalling '{app.name}'.\n\n"
            f"Leftover files found: {len(review_items)} item(s) ({format_bytes(review_bytes)})\n"
            f"Protected saves/configs kept safe: {len(prot_items)} item(s) ({format_bytes(prot_bytes)})\n\n"
            "Would you like to review the leftover files now?"
        )
        if messagebox.askyesno("Leftover Files Found", msg):
            self._search_var.set(app.name)
            self._select_tab("review")
        self.start_scan()

    def _clean_selected(self) -> None:
        if self._report is None:
            return
        in_protected_tab = self._filter_var.get() == "protected"
        selected = [
            i
            for i in self._report.items
            if i.selected and (in_protected_tab or i.safety != SafetyLevel.PROTECTED)
        ]
        if not selected:
            messagebox.showinfo("Steambloat", "Check one or more items first.")
            return

        total_bytes = sum(i.size_bytes for i in selected)

        if in_protected_tab:
            confirmed = messagebox.askyesno(
                "Warning: Deleting Protected Files",
                f"You are about to move {len(selected)} PROTECTED item(s) ({format_bytes(total_bytes)}) "
                "to the Recycle Bin!\n\n"
                "WARNING: These files were flagged as saves, profiles, or user configs. "
                "Removing them may erase your game progress or settings.\n\n"
                "Double-check your selection before continuing. Items will go to the Recycle Bin.",
                icon="warning",
            )
        else:
            confirmed = messagebox.askyesno(
                "Move to Recycle Bin",
                f"Move {len(selected)} selected item(s) ({format_bytes(total_bytes)}) to the Recycle Bin?\n\n"
                "Note: Steambloat isn't perfect and can occasionally misclassify files (especially for older games). "
                "Please double-check your selected items before continuing.\n\n"
                "Items will be sent to your Recycle Bin so you can restore them if needed.",
            )
        if not confirmed:
            return

        self._clean_btn.configure(state="disabled")
        self._rescan_btn.configure(state="disabled")
        self._summary_lbl.configure(text="Moving selected items to Recycle Bin...")
        self._show_loading(
            f"Moving {len(selected)} item(s) ({format_bytes(total_bytes)}) to Recycle Bin..."
        )

        def worker() -> None:
            print(
                f"[Steambloat] Moving {len(selected)} item(s) ({format_bytes(total_bytes)}) to Recycle Bin "
                f"(allow_protected={in_protected_tab})..."
            )
            result = clean_items(
                self._report.items,
                dry_run=False,
                permanent=False,
                allow_protected=in_protected_tab,
            )
            print(
                f"[Steambloat] Cleanup finished: {len(result.removed)} moved to Recycle Bin "
                f"({format_bytes(result.bytes_freed)}), {len(result.errors)} error(s)."
            )
            self.after(0, lambda: self._on_clean_done(result))

        threading.Thread(target=worker, daemon=True).start()

    def _on_clean_done(self, result) -> None:
        self._hide_loading()
        msg = (
            f"Moved {len(result.removed)} item(s) to the Recycle Bin.\n"
            f"Space freed: {format_bytes(result.bytes_freed)}"
        )
        if result.errors:
            msg += f"\n\n{len(result.errors)} error(s) occurred (e.g. {result.errors[0].error})."
            messagebox.showwarning("Cleanup Finished with Errors", msg)
        else:
            messagebox.showinfo("Cleanup Complete", msg)

        self.start_scan()


def launch_gui(
    steam_path: Path | None = None,
    extra_libraries: list[Path] | None = None,
    fetch_names: bool = False,
) -> int:
    """Launch the Steambloat desktop GUI."""
    app = SteambloatGUI(
        steam_path=steam_path,
        extra_libraries=extra_libraries,
        fetch_names=fetch_names,
    )
    app.mainloop()
    return 0
