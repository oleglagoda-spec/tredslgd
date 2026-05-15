from __future__ import annotations

import asyncio
from datetime import datetime
import json
import shutil
import threading
from pathlib import Path
import sys
import tkinter as tk
from tkinter import filedialog, messagebox
from typing import Any, Callable, Coroutine

import customtkinter as ctk

from control_center.config import (
    add_account_to_config,
    load_config,
    remove_account_from_config,
)
from control_center.models import AccountConfig, AppConfig, ProxyConfig
from control_center.services.llm_client import LLMClient
from control_center.services.media_processor import prepare_image_variant
from control_center.services.platform_gateway import BrowserGateway
from control_center.storage import AccountCabinetStore


DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)

COLOR_BG = "#060606"
COLOR_PANEL = "#0f0f0f"
COLOR_PANEL_ALT = "#141414"
COLOR_BORDER = "#202020"
COLOR_TEXT = "#f2f2f2"
COLOR_MUTED = "#a1a1a1"
COLOR_ACID = "#8AFF00"
COLOR_ACID_HOVER = "#9DFF2F"
COLOR_ACID_DARK = "#6BD000"


class AccountWizardDialog:
    def __init__(self, parent: ctk.CTk, proxy_names: list[str]) -> None:
        self.top = ctk.CTkToplevel(parent)
        self.top.title("Add Threads account")
        self.top.geometry("640x510")
        self.top.resizable(False, False)
        self.top.transient(parent)
        self.top.grab_set()

        self.result: dict[str, Any] | None = None

        self._proxy_values = ["<none>", *proxy_names]
        self.account_id = tk.StringVar()
        self.proxy_name = tk.StringVar(value=self._proxy_values[0])
        self.timezone = tk.StringVar(value="UTC")
        self.locale = tk.StringVar(value="en-US")
        self.viewport_width = tk.StringVar(value="1366")
        self.viewport_height = tk.StringVar(value="768")
        self.user_agent = tk.StringVar(value=DEFAULT_USER_AGENT)
        self.connect_now = tk.BooleanVar(value=True)
        self.session_file = tk.StringVar(value="")

        self._build()

    def _build(self) -> None:
        wrap = ctk.CTkFrame(self.top, fg_color=COLOR_BG, corner_radius=0)
        wrap.pack(fill="both", expand=True)
        form = ctk.CTkFrame(wrap, fg_color=COLOR_PANEL, corner_radius=14, border_width=1, border_color=COLOR_BORDER)
        form.pack(fill="both", expand=True, padx=18, pady=18)
        form.grid_columnconfigure(1, weight=1)

        self._field_label(form, "Account ID", 0)
        ctk.CTkEntry(form, textvariable=self.account_id).grid(row=0, column=1, sticky="ew", padx=8, pady=6)

        self._field_label(form, "Proxy", 1)
        ctk.CTkComboBox(form, variable=self.proxy_name, values=self._proxy_values).grid(row=1, column=1, sticky="ew", padx=8, pady=6)

        self._field_label(form, "Timezone", 2)
        ctk.CTkEntry(form, textvariable=self.timezone).grid(row=2, column=1, sticky="ew", padx=8, pady=6)

        self._field_label(form, "Locale", 3)
        ctk.CTkEntry(form, textvariable=self.locale).grid(row=3, column=1, sticky="ew", padx=8, pady=6)

        self._field_label(form, "Viewport", 4)
        vp = ctk.CTkFrame(form, fg_color="transparent")
        vp.grid(row=4, column=1, sticky="w", padx=8, pady=6)
        ctk.CTkEntry(vp, textvariable=self.viewport_width, width=90).pack(side="left")
        ctk.CTkLabel(vp, text="x", text_color=COLOR_MUTED).pack(side="left", padx=6)
        ctk.CTkEntry(vp, textvariable=self.viewport_height, width=90).pack(side="left")

        self._field_label(form, "User-Agent", 5)
        ctk.CTkEntry(form, textvariable=self.user_agent).grid(row=5, column=1, sticky="ew", padx=8, pady=6)

        self._field_label(form, "Session JSON", 6)
        row = ctk.CTkFrame(form, fg_color="transparent")
        row.grid(row=6, column=1, sticky="ew", padx=8, pady=6)
        row.grid_columnconfigure(0, weight=1)
        ctk.CTkEntry(row, textvariable=self.session_file).grid(row=0, column=0, sticky="ew", padx=(0, 8))
        ctk.CTkButton(row, text="Browse", width=110, command=self._browse_session, **_secondary_btn()).grid(row=0, column=1)

        ctk.CTkCheckBox(form, text="Connect now (open browser login after add)", variable=self.connect_now).grid(
            row=7, column=1, sticky="w", padx=8, pady=(8, 4)
        )

        ctk.CTkLabel(
            form,
            text=(
                "If Session JSON is provided, account gets connected immediately.\n"
                "Otherwise Connect now opens browser for manual login."
            ),
            text_color=COLOR_MUTED,
            justify="left",
        ).grid(row=8, column=0, columnspan=2, sticky="w", padx=8, pady=(4, 14))

        btns = ctk.CTkFrame(form, fg_color="transparent")
        btns.grid(row=9, column=0, columnspan=2, sticky="e", padx=8, pady=(0, 8))
        ctk.CTkButton(btns, text="Cancel", command=self._on_cancel, **_secondary_btn()).pack(side="right")
        ctk.CTkButton(btns, text="Add account", command=self._on_submit, **_primary_btn()).pack(side="right", padx=(0, 8))

    def _field_label(self, parent: ctk.CTkFrame, text: str, row: int) -> None:
        ctk.CTkLabel(parent, text=text, text_color=COLOR_TEXT).grid(row=row, column=0, sticky="w", padx=10, pady=6)

    def _browse_session(self) -> None:
        file_path = filedialog.askopenfilename(
            title="Select storage_state JSON",
            filetypes=[("JSON", "*.json"), ("All files", "*.*")],
            parent=self.top,
        )
        if file_path:
            self.session_file.set(file_path)

    def _on_cancel(self) -> None:
        self.result = None
        self.top.destroy()

    def _on_submit(self) -> None:
        account_id = self.account_id.get().strip()
        if not account_id:
            messagebox.showwarning("Missing ID", "Account ID is required.", parent=self.top)
            return
        if " " in account_id:
            messagebox.showwarning("Invalid ID", "Use ID without spaces.", parent=self.top)
            return

        try:
            viewport_width = int(self.viewport_width.get().strip())
            viewport_height = int(self.viewport_height.get().strip())
        except ValueError:
            messagebox.showwarning("Invalid viewport", "Viewport must be numeric.", parent=self.top)
            return

        if viewport_width < 320 or viewport_height < 320:
            messagebox.showwarning("Invalid viewport", "Viewport is too small.", parent=self.top)
            return

        session_file = self.session_file.get().strip()
        if session_file and not Path(session_file).exists():
            messagebox.showwarning("Missing file", "Session JSON file not found.", parent=self.top)
            return

        proxy_name = self.proxy_name.get().strip()
        if proxy_name == "<none>":
            proxy_name = None

        self.result = {
            "id": account_id,
            "user_agent": self.user_agent.get().strip() or DEFAULT_USER_AGENT,
            "viewport_width": viewport_width,
            "viewport_height": viewport_height,
            "locale": self.locale.get().strip() or "en-US",
            "timezone": self.timezone.get().strip() or "UTC",
            "proxy_name": proxy_name or None,
            "connect_now": bool(self.connect_now.get()),
            "session_file": session_file,
        }
        self.top.destroy()

    def show(self) -> dict[str, Any] | None:
        self.top.wait_window()
        return self.result


class ControlCenterUI:
    def __init__(self) -> None:
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("green")

        self.root = ctk.CTk()
        self.root.title("Threads Control Center")
        self.root.geometry("1320x860")
        self.root.minsize(1140, 760)
        self.root.configure(fg_color=COLOR_BG)

        self.base_dir = self._detect_base_dir()
        self.config_path = tk.StringVar(value=str(self._default_config_path()))
        self.media_in_path = tk.StringVar(value=str(Path("data/media_in/input.jpg")))
        self.media_out_path = tk.StringVar(value=str(Path("data/media_out/output.jpg")))
        self.status_text = tk.StringVar(value="Idle")
        self.config_summary = tk.StringVar(value="Config not loaded")
        self.accounts_summary = tk.StringVar(value="Accounts: 0")
        self.proxies_summary = tk.StringVar(value="Proxies: 0")

        self.selected_account_id = tk.StringVar(value="")
        self.connected_var = tk.StringVar(value="Not connected")
        self.posts_total_var = tk.StringVar(value="0")
        self.scheduled_total_var = tk.StringVar(value="0")
        self.today_var = tk.StringVar(value="0")
        self.failed_var = tk.StringVar(value="0")
        self.last_update_var = tk.StringVar(value="-")
        self.tone_file_var = tk.StringVar(value="No tone file")
        self.session_file_var = tk.StringVar(value="No session file")
        self.proxy_enabled_var = tk.BooleanVar(value=False)
        self.proxy_server_var = tk.StringVar(value="")
        self.proxy_username_var = tk.StringVar(value="")
        self.proxy_password_var = tk.StringVar(value="")
        self.schedule_time_var = tk.StringVar(value="09:30")
        self.schedule_task_var = tk.StringVar(value="Generate short post caption")
        self.neuro_min_likes_var = tk.StringVar(value="0")
        self.neuro_min_comments_var = tk.StringVar(value="0")

        self._busy = False
        self._app_cfg: AppConfig | None = None
        self._accounts: list[AccountConfig] = []
        self._proxies: dict[str, ProxyConfig] = {}
        self._account_buttons: dict[str, ctk.CTkFrame] = {}
        self._job_counter = 0
        self._active_job_id: str | None = None
        self._jobs: list[dict[str, Any]] = []

        self.cabinet_store = AccountCabinetStore(
            db_path=self._resolve_data_path("account_cabinets.json"),
            cabinets_root=self._resolve_data_path("cabinets"),
        )

        self._build_layout()
        self._refresh_config_preview()

    @staticmethod
    def _detect_base_dir() -> Path:
        if getattr(sys, "frozen", False):
            return Path(sys.executable).resolve().parent
        return Path(__file__).resolve().parents[2]

    def _default_config_path(self) -> Path:
        candidates = [
            Path.cwd() / "configs" / "app.yaml",
            self.base_dir / "configs" / "app.yaml",
            self.base_dir.parent / "configs" / "app.yaml",
        ]
        for candidate in candidates:
            if candidate.exists():
                return candidate
        return self.base_dir / "configs" / "app.yaml"

    def _resolve_runtime_path(self, raw_path: str | Path) -> Path:
        path = Path(raw_path)
        if path.is_absolute():
            return path

        candidates = [
            Path.cwd() / path,
            self.base_dir / path,
            self.base_dir.parent / path,
        ]
        for candidate in candidates:
            if candidate.exists():
                return candidate
        return self.base_dir / path

    def _resolve_data_path(self, relative_path: str) -> Path:
        return self.base_dir / "data" / relative_path

    def _sessions_dir(self) -> Path:
        path = self._resolve_data_path("sessions")
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _build_layout(self) -> None:
        root = ctk.CTkFrame(self.root, fg_color=COLOR_BG, corner_radius=0)
        root.pack(fill="both", expand=True, padx=14, pady=14)
        root.grid_columnconfigure(1, weight=1)
        root.grid_rowconfigure(2, weight=1)

        header = ctk.CTkFrame(root, fg_color="transparent")
        header.grid(row=0, column=0, columnspan=2, sticky="ew")
        ctk.CTkLabel(
            header,
            text="Threads Control Center",
            font=ctk.CTkFont(size=30, weight="bold"),
            text_color=COLOR_TEXT,
        ).pack(anchor="w")
        ctk.CTkLabel(
            header,
            text="Personal account cabinets, scheduling, media, and LLM workflows",
            text_color=COLOR_MUTED,
        ).pack(anchor="w", pady=(2, 0))

        config_card = ctk.CTkFrame(root, fg_color=COLOR_PANEL, corner_radius=14, border_width=1, border_color=COLOR_BORDER)
        config_card.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(12, 10))
        config_card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(config_card, text="YAML config", text_color=COLOR_MUTED).grid(row=0, column=0, padx=10, pady=10, sticky="w")
        ctk.CTkEntry(config_card, textvariable=self.config_path).grid(row=0, column=1, padx=8, pady=10, sticky="ew")
        ctk.CTkButton(config_card, text="Browse", command=self._pick_config, width=110, **_secondary_btn()).grid(row=0, column=2, padx=6, pady=10)
        ctk.CTkButton(config_card, text="Reload", command=self._refresh_config_preview, width=110, **_primary_btn()).grid(row=0, column=3, padx=(0, 10), pady=10)
        ctk.CTkLabel(config_card, textvariable=self.config_summary, text_color=COLOR_ACID).grid(row=1, column=0, columnspan=4, sticky="w", padx=10, pady=(0, 2))
        ctk.CTkLabel(config_card, textvariable=self.accounts_summary, text_color=COLOR_MUTED).grid(row=2, column=0, columnspan=2, sticky="w", padx=10, pady=(0, 10))
        ctk.CTkLabel(config_card, textvariable=self.proxies_summary, text_color=COLOR_MUTED).grid(row=2, column=2, columnspan=2, sticky="w", padx=6, pady=(0, 10))

        sidebar = ctk.CTkFrame(root, fg_color=COLOR_PANEL, corner_radius=14, border_width=1, border_color=COLOR_BORDER)
        sidebar.grid(row=2, column=0, sticky="nsew", padx=(0, 10))
        sidebar.grid_rowconfigure(2, weight=1)
        ctk.CTkLabel(sidebar, text="Account Cabinets", font=ctk.CTkFont(size=18, weight="bold")).grid(row=0, column=0, sticky="w", padx=12, pady=(12, 8))
        ctk.CTkButton(sidebar, text="+ Add account", command=self._on_open_add_account_wizard, **_primary_btn()).grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 10))
        self.accounts_scroll = ctk.CTkScrollableFrame(sidebar, fg_color=COLOR_PANEL_ALT, corner_radius=10, border_width=1, border_color=COLOR_BORDER)
        self.accounts_scroll.grid(row=2, column=0, sticky="nsew", padx=12, pady=(0, 12))
        self.accounts_scroll.grid_columnconfigure(0, weight=1)

        main = ctk.CTkFrame(root, fg_color="transparent")
        main.grid(row=2, column=1, sticky="nsew")
        main.grid_rowconfigure(2, weight=1)

        actions = ctk.CTkFrame(main, fg_color=COLOR_PANEL, corner_radius=14, border_width=1, border_color=COLOR_BORDER)
        actions.grid(row=0, column=0, sticky="ew")
        actions.grid_columnconfigure((0, 1, 2), weight=1)
        self.btn_check_ollama = ctk.CTkButton(actions, text="Check LLM", command=self._on_check_ollama, **_primary_btn())
        self.btn_check_ollama.grid(row=0, column=0, padx=10, pady=12, sticky="ew")
        self.btn_run_batch = ctk.CTkButton(actions, text="Run Connected Accounts", command=self._on_run_batch, **_primary_btn())
        self.btn_run_batch.grid(row=0, column=1, padx=10, pady=12, sticky="ew")
        self.btn_prepare_media = ctk.CTkButton(actions, text="Prepare Media Variant", command=self._on_prepare_media, **_secondary_btn())
        self.btn_prepare_media.grid(row=0, column=2, padx=10, pady=12, sticky="ew")

        sel = ctk.CTkFrame(main, fg_color="transparent")
        sel.grid(row=1, column=0, sticky="ew", pady=(10, 8))
        ctk.CTkLabel(sel, text="Selected account:", text_color=COLOR_MUTED).pack(side="left")
        ctk.CTkLabel(sel, textvariable=self.selected_account_id, text_color=COLOR_ACID, font=ctk.CTkFont(size=16, weight="bold")).pack(side="left", padx=(6, 0))

        self.tabs = ctk.CTkTabview(
            main,
            fg_color=COLOR_PANEL,
            segmented_button_fg_color="#111111",
            segmented_button_selected_color=COLOR_ACID_DARK,
            segmented_button_selected_hover_color=COLOR_ACID_DARK,
            segmented_button_unselected_color="#111111",
            segmented_button_unselected_hover_color="#1a1a1a",
            text_color=COLOR_TEXT,
            corner_radius=14,
            border_width=1,
            border_color=COLOR_BORDER,
        )
        self.tabs.grid(row=2, column=0, sticky="nsew")
        tab_dashboard = self.tabs.add("Dashboard")
        tab_assets = self.tabs.add("Assets")
        tab_schedule = self.tabs.add("Scheduling")
        tab_jobs = self.tabs.add("Jobs Queue")
        self._build_dashboard_tab(tab_dashboard)
        self._build_assets_tab(tab_assets)
        self._build_schedule_tab(tab_schedule)
        self._build_jobs_tab(tab_jobs)

        logs = ctk.CTkFrame(main, fg_color=COLOR_PANEL, corner_radius=14, border_width=1, border_color=COLOR_BORDER)
        logs.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        ctk.CTkLabel(logs, text="Execution Log", font=ctk.CTkFont(size=15, weight="bold")).pack(anchor="w", padx=12, pady=(10, 6))
        self.log_box = ctk.CTkTextbox(logs, height=140, fg_color="#070707", border_width=1, border_color=COLOR_BORDER)
        self.log_box.pack(fill="x", padx=12, pady=(0, 12))

        footer = ctk.CTkFrame(root, fg_color="transparent")
        footer.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.progress = ctk.CTkProgressBar(footer, mode="indeterminate", progress_color=COLOR_ACID_DARK)
        self.progress.pack(side="left", fill="x", expand=True, padx=(0, 12))
        ctk.CTkLabel(footer, textvariable=self.status_text, text_color=COLOR_MUTED).pack(side="right")

    def _build_dashboard_tab(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure((0, 1), weight=1)
        parent.grid_rowconfigure(2, weight=1)

        connection = ctk.CTkFrame(parent, fg_color=COLOR_PANEL_ALT, corner_radius=12, border_width=1, border_color=COLOR_BORDER)
        connection.grid(row=0, column=0, sticky="nsew", padx=(8, 6), pady=(8, 6))
        ctk.CTkLabel(connection, text="Connection", font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=10, pady=(8, 4))
        ctk.CTkLabel(connection, textvariable=self.connected_var, text_color=COLOR_ACID).pack(anchor="w", padx=10)
        self.btn_add_account = ctk.CTkButton(connection, text="Connect account", command=self._on_add_account, **_primary_btn())
        self.btn_add_account.pack(anchor="w", padx=10, pady=10)
        ctk.CTkLabel(connection, text="Session state file", text_color=COLOR_MUTED).pack(anchor="w", padx=10, pady=(0, 2))
        ctk.CTkLabel(connection, textvariable=self.session_file_var, text_color=COLOR_TEXT, wraplength=420).pack(anchor="w", padx=10, pady=(0, 8))

        stats = ctk.CTkFrame(parent, fg_color=COLOR_PANEL_ALT, corner_radius=12, border_width=1, border_color=COLOR_BORDER)
        stats.grid(row=0, column=1, sticky="nsew", padx=(6, 8), pady=(8, 6))
        ctk.CTkLabel(stats, text="KPIs", font=ctk.CTkFont(size=14, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(8, 4))
        self._kpi(stats, "Posts total", self.posts_total_var, 1)
        self._kpi(stats, "Scheduled posts", self.scheduled_total_var, 2)
        self._kpi(stats, "Published today", self.today_var, 3)
        self._kpi(stats, "Failed jobs", self.failed_var, 4)
        self._kpi(stats, "Last update", self.last_update_var, 5)

        profile = ctk.CTkFrame(parent, fg_color=COLOR_PANEL_ALT, corner_radius=12, border_width=1, border_color=COLOR_BORDER)
        profile.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=8, pady=(6, 6))
        profile.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(profile, text="Connection Profile", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=10, pady=(8, 6)
        )
        ctk.CTkCheckBox(
            profile,
            text="Use custom proxy for this account",
            variable=self.proxy_enabled_var,
        ).grid(row=1, column=0, columnspan=3, sticky="w", padx=10, pady=(0, 8))
        ctk.CTkLabel(profile, text="Proxy server", text_color=COLOR_MUTED).grid(row=2, column=0, sticky="w", padx=10, pady=3)
        ctk.CTkEntry(profile, textvariable=self.proxy_server_var, placeholder_text="http://host:port or socks5://host:port").grid(
            row=2, column=1, columnspan=2, sticky="ew", padx=10, pady=3
        )
        ctk.CTkLabel(profile, text="Proxy username", text_color=COLOR_MUTED).grid(row=3, column=0, sticky="w", padx=10, pady=3)
        ctk.CTkEntry(profile, textvariable=self.proxy_username_var).grid(row=3, column=1, columnspan=2, sticky="ew", padx=10, pady=3)
        ctk.CTkLabel(profile, text="Proxy password", text_color=COLOR_MUTED).grid(row=4, column=0, sticky="w", padx=10, pady=3)
        ctk.CTkEntry(profile, textvariable=self.proxy_password_var, show="*").grid(row=4, column=1, columnspan=2, sticky="ew", padx=10, pady=3)
        ctk.CTkButton(profile, text="Save proxy", command=self._on_save_connection_profile, **_primary_btn()).grid(
            row=5, column=1, sticky="w", padx=10, pady=8
        )
        ctk.CTkButton(profile, text="Clear proxy", command=self._on_clear_connection_profile, **_secondary_btn()).grid(
            row=5, column=2, sticky="e", padx=10, pady=8
        )
        ctk.CTkButton(profile, text="Import cookies/session JSON", command=self._on_import_cookies_for_selected, **_secondary_btn()).grid(
            row=6, column=0, columnspan=3, sticky="ew", padx=10, pady=(0, 10)
        )

        perf = ctk.CTkFrame(parent, fg_color=COLOR_PANEL_ALT, corner_radius=12, border_width=1, border_color=COLOR_BORDER)
        perf.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=8, pady=(6, 8))
        ctk.CTkLabel(perf, text="Performance", font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=10, pady=(8, 4))
        self.performance_canvas = tk.Canvas(
            perf,
            height=210,
            bg="#060606",
            bd=0,
            highlightthickness=1,
            highlightbackground=COLOR_BORDER,
        )
        self.performance_canvas.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def _build_assets_tab(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure((0, 1), weight=1)
        parent.grid_rowconfigure(1, weight=1)

        media = ctk.CTkFrame(parent, fg_color=COLOR_PANEL_ALT, corner_radius=12, border_width=1, border_color=COLOR_BORDER)
        media.grid(row=0, column=0, sticky="nsew", padx=(8, 6), pady=(8, 6))
        ctk.CTkLabel(media, text="Media files", font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=10, pady=(8, 4))
        ctk.CTkButton(media, text="Upload media", command=self._on_upload_media, **_secondary_btn()).pack(anchor="w", padx=10, pady=(0, 8))
        self.media_box = ctk.CTkTextbox(media, fg_color="#070707", border_width=1, border_color=COLOR_BORDER)
        self.media_box.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        captions = ctk.CTkFrame(parent, fg_color=COLOR_PANEL_ALT, corner_radius=12, border_width=1, border_color=COLOR_BORDER)
        captions.grid(row=0, column=1, sticky="nsew", padx=(6, 8), pady=(8, 6))
        ctk.CTkLabel(captions, text="Captions / signatures", font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=10, pady=(8, 4))
        ctk.CTkButton(captions, text="Upload captions file", command=self._on_upload_captions, **_secondary_btn()).pack(anchor="w", padx=10, pady=(0, 8))
        self.captions_box = ctk.CTkTextbox(captions, fg_color="#070707", border_width=1, border_color=COLOR_BORDER)
        self.captions_box.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        tone = ctk.CTkFrame(parent, fg_color=COLOR_PANEL_ALT, corner_radius=12, border_width=1, border_color=COLOR_BORDER)
        tone.grid(row=1, column=0, columnspan=2, sticky="nsew", padx=8, pady=(6, 8))
        tone.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(tone, text="Tone of voice", font=ctk.CTkFont(size=14, weight="bold")).grid(row=0, column=0, sticky="w", padx=10, pady=(10, 4))
        ctk.CTkLabel(tone, textvariable=self.tone_file_var, text_color=COLOR_MUTED).grid(row=1, column=0, sticky="w", padx=10, pady=(0, 10))
        ctk.CTkButton(tone, text="Upload instruction file", command=self._on_upload_tone, **_primary_btn()).grid(row=0, column=1, rowspan=2, padx=10, pady=10)

    def _build_schedule_tab(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(2, weight=1)

        form = ctk.CTkFrame(parent, fg_color=COLOR_PANEL_ALT, corner_radius=12, border_width=1, border_color=COLOR_BORDER)
        form.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 6))
        form.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(form, text="Time (HH:MM)").grid(row=0, column=0, sticky="w", padx=10, pady=(10, 6))
        ctk.CTkEntry(form, textvariable=self.schedule_time_var, width=110).grid(row=0, column=1, sticky="w", padx=(0, 10), pady=(10, 6))
        ctk.CTkLabel(form, text="Task for LLM").grid(row=1, column=0, sticky="w", padx=10, pady=(0, 10))
        ctk.CTkEntry(form, textvariable=self.schedule_task_var).grid(row=1, column=1, sticky="ew", padx=(0, 10), pady=(0, 10))
        ctk.CTkButton(form, text="Add timer", command=self._on_add_schedule, **_primary_btn()).grid(row=0, column=2, rowspan=2, padx=10, pady=10)

        filters = ctk.CTkFrame(parent, fg_color=COLOR_PANEL_ALT, corner_radius=12, border_width=1, border_color=COLOR_BORDER)
        filters.grid(row=1, column=0, sticky="ew", padx=8, pady=(0, 6))
        filters.grid_columnconfigure(1, weight=1)
        filters.grid_columnconfigure(3, weight=1)
        ctk.CTkLabel(filters, text="Neurocomment Filters", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, columnspan=3, sticky="w", padx=10, pady=(8, 4)
        )
        ctk.CTkLabel(
            filters,
            text="Comment only posts that match engagement thresholds",
            text_color=COLOR_MUTED,
        ).grid(row=1, column=0, columnspan=3, sticky="w", padx=10, pady=(0, 8))
        ctk.CTkLabel(filters, text="Min likes", text_color=COLOR_MUTED).grid(row=2, column=0, sticky="w", padx=10, pady=(0, 8))
        ctk.CTkEntry(filters, textvariable=self.neuro_min_likes_var, width=120).grid(row=2, column=1, sticky="w", padx=(0, 10), pady=(0, 8))
        ctk.CTkLabel(filters, text="Min comments", text_color=COLOR_MUTED).grid(row=2, column=2, sticky="w", padx=(0, 10), pady=(0, 8))
        ctk.CTkEntry(filters, textvariable=self.neuro_min_comments_var, width=120).grid(row=2, column=3, sticky="w", padx=(0, 10), pady=(0, 8))
        ctk.CTkButton(filters, text="Save filters", command=self._on_save_neurocomment_filters, **_primary_btn()).grid(
            row=3, column=0, columnspan=4, sticky="ew", padx=10, pady=(0, 10)
        )

        box = ctk.CTkFrame(parent, fg_color=COLOR_PANEL_ALT, corner_radius=12, border_width=1, border_color=COLOR_BORDER)
        box.grid(row=2, column=0, sticky="nsew", padx=8, pady=(6, 8))
        ctk.CTkLabel(box, text="Scheduled jobs", font=ctk.CTkFont(size=14, weight="bold")).pack(anchor="w", padx=10, pady=(8, 4))
        self.schedule_box = ctk.CTkTextbox(box, fg_color="#070707", border_width=1, border_color=COLOR_BORDER)
        self.schedule_box.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def _build_jobs_tab(self, parent: ctk.CTkFrame) -> None:
        parent.grid_columnconfigure(0, weight=1)
        parent.grid_rowconfigure(1, weight=1)

        top = ctk.CTkFrame(parent, fg_color=COLOR_PANEL_ALT, corner_radius=12, border_width=1, border_color=COLOR_BORDER)
        top.grid(row=0, column=0, sticky="ew", padx=8, pady=(8, 6))
        top.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(top, text="Async task queue", font=ctk.CTkFont(size=14, weight="bold")).grid(
            row=0, column=0, sticky="w", padx=10, pady=(10, 6)
        )
        ctk.CTkButton(top, text="Clear finished", command=self._clear_finished_jobs, width=130, **_secondary_btn()).grid(
            row=0, column=1, padx=10, pady=(10, 6)
        )
        ctk.CTkLabel(
            top,
            text="Statuses: queued / running / done / failed",
            text_color=COLOR_MUTED,
        ).grid(row=1, column=0, columnspan=2, sticky="w", padx=10, pady=(0, 10))

        box = ctk.CTkFrame(parent, fg_color=COLOR_PANEL_ALT, corner_radius=12, border_width=1, border_color=COLOR_BORDER)
        box.grid(row=1, column=0, sticky="nsew", padx=8, pady=(6, 8))
        self.jobs_box = ctk.CTkTextbox(box, fg_color="#070707", border_width=1, border_color=COLOR_BORDER)
        self.jobs_box.pack(fill="both", expand=True, padx=10, pady=10)
        self._render_jobs()

    def _kpi(self, parent: ctk.CTkFrame, name: str, var: tk.StringVar, row: int) -> None:
        ctk.CTkLabel(parent, text=name, text_color=COLOR_MUTED).grid(row=row, column=0, sticky="w", padx=10, pady=2)
        ctk.CTkLabel(parent, textvariable=var, text_color=COLOR_ACID).grid(row=row, column=1, sticky="e", padx=10, pady=2)

    def _set_busy(self, busy: bool, status: str) -> None:
        self._busy = busy
        self.status_text.set(status)
        if busy:
            self.progress.start()
        else:
            self.progress.stop()

    def _refresh_config_preview(self) -> None:
        try:
            app_cfg, accounts, proxies = load_config(
                self._resolve_runtime_path(self.config_path.get())
            )
            self._app_cfg = app_cfg
            self._accounts = accounts
            self._proxies = proxies
            account_ids = [account.account_id for account in accounts]
            self.cabinet_store.sync_from_config_ids(account_ids)

            self.config_summary.set(
                f"Headless: {app_cfg.headless} | Max concurrent: {app_cfg.max_concurrent_accounts} | LLM: {app_cfg.llm_model}"
            )
            self.accounts_summary.set(f"Accounts: {len(accounts)}")
            self.proxies_summary.set(f"Proxies: {len(proxies)}")
            self._render_account_sidebar()
            self._log("Configuration loaded.")
        except Exception as exc:  # noqa: BLE001
            self.config_summary.set("Config load failed")
            self.accounts_summary.set("Accounts: ?")
            self.proxies_summary.set("Proxies: ?")
            self._log(f"[ERROR] Failed to load config: {exc}")

    def _render_account_sidebar(self) -> None:
        for child in self.accounts_scroll.winfo_children():
            child.destroy()
        self._account_buttons.clear()

        cabinets = self.cabinet_store.list_accounts()
        for cabinet in cabinets:
            account_id = cabinet["id"]
            connected = cabinet["connected"]
            status_color = COLOR_ACID if connected else "#b65f00"
            custom_proxy = bool(cabinet.get("connection_profile", {}).get("enabled"))
            card = ctk.CTkFrame(
                self.accounts_scroll,
                fg_color="#121212" if self.selected_account_id.get() == account_id else "#0c0c0c",
                corner_radius=10,
                border_width=1,
                border_color=COLOR_ACID_DARK if self.selected_account_id.get() == account_id else COLOR_BORDER,
            )
            card.grid(sticky="ew", padx=4, pady=4)
            card.grid_columnconfigure(1, weight=1)

            ctk.CTkLabel(card, text="*", text_color=status_color).grid(row=0, column=0, padx=(8, 6), pady=8)
            ctk.CTkLabel(card, text=account_id, text_color=COLOR_TEXT, font=ctk.CTkFont(weight="bold")).grid(row=0, column=1, sticky="w")
            ctk.CTkLabel(card, text=f"Schedules: {len(cabinet['schedules'])}", text_color=COLOR_MUTED).grid(row=1, column=1, sticky="w", pady=(0, 8))
            proxy_label = "Proxy: custom" if custom_proxy else "Proxy: default"
            ctk.CTkLabel(card, text=proxy_label, text_color=COLOR_MUTED).grid(row=2, column=1, sticky="w", pady=(0, 8))
            actions = ctk.CTkFrame(card, fg_color="transparent")
            actions.grid(row=0, column=2, rowspan=3, padx=8, pady=8)
            ctk.CTkButton(
                actions,
                text="Open",
                width=70,
                command=lambda aid=account_id: self._select_account(aid),
                **_secondary_btn(),
            ).pack(pady=(0, 6))
            ctk.CTkButton(
                actions,
                text="Delete",
                width=70,
                command=lambda aid=account_id: self._on_delete_account(aid),
                **_danger_btn(),
            ).pack()
            self._account_buttons[account_id] = card

        if cabinets:
            current = self.selected_account_id.get()
            target = current if any(c["id"] == current for c in cabinets) else cabinets[0]["id"]
            self._select_account(target, refresh_sidebar=False)
        else:
            self.selected_account_id.set("")
            self._refresh_selected_cabinet()

    def _select_account(self, account_id: str, refresh_sidebar: bool = True) -> None:
        self.selected_account_id.set(account_id)
        self._refresh_selected_cabinet()
        if refresh_sidebar:
            self._render_account_sidebar()

    def _refresh_selected_cabinet(self) -> None:
        account_id = self.selected_account_id.get()
        if not account_id:
            self.connected_var.set("Not selected")
            self._clear_boxes()
            return

        cabinet = self.cabinet_store.get_account(account_id)
        self.connected_var.set("Connected" if cabinet["connected"] else "Not connected")
        self.posts_total_var.set(str(cabinet["dashboard"]["posts_total"]))
        self.scheduled_total_var.set(str(cabinet["dashboard"]["scheduled_posts"]))
        self.today_var.set(str(cabinet["dashboard"]["published_today"]))
        self.failed_var.set(str(cabinet["dashboard"]["failed_jobs"]))
        self.last_update_var.set(cabinet["dashboard"]["last_update"] or "-")
        self.tone_file_var.set(cabinet["tone_of_voice_file"] or "No tone file")
        self.session_file_var.set(cabinet.get("session_state_file") or "No session file")

        proxy_profile = self.cabinet_store.get_proxy_profile(account_id)
        self.proxy_enabled_var.set(bool(proxy_profile["enabled"]))
        self.proxy_server_var.set(proxy_profile["server"])
        self.proxy_username_var.set(proxy_profile["username"])
        self.proxy_password_var.set(proxy_profile["password"])

        filters = self.cabinet_store.get_neurocomment_filters(account_id)
        self.neuro_min_likes_var.set(str(filters["min_likes"]))
        self.neuro_min_comments_var.set(str(filters["min_comments"]))

        if cabinet["connected"]:
            self.btn_add_account.pack_forget()
        else:
            if not self.btn_add_account.winfo_manager():
                self.btn_add_account.pack(anchor="w", padx=10, pady=10)

        self._fill_textbox(self.media_box, cabinet["media_files"])
        self._fill_textbox(self.captions_box, cabinet["captions_files"])
        self._fill_schedules(cabinet["schedules"])
        self._draw_performance_chart(cabinet["dashboard"]["performance_points"])

    def _fill_textbox(self, box: ctk.CTkTextbox, values: list[str]) -> None:
        box.configure(state="normal")
        box.delete("1.0", "end")
        if not values:
            box.insert("1.0", "No files uploaded yet.")
        else:
            box.insert("1.0", "\n".join(values))
        box.configure(state="disabled")

    def _fill_schedules(self, schedules: list[dict[str, Any]]) -> None:
        lines = []
        for item in schedules:
            enabled = "ON" if item.get("enabled", True) else "OFF"
            lines.append(f"{item.get('time', '-')} | {enabled} | {item.get('task', '-')}")
        self._fill_textbox(self.schedule_box, lines)

    def _draw_performance_chart(self, points: list[int]) -> None:
        self.performance_canvas.delete("all")
        self.performance_canvas.update_idletasks()
        w = int(self.performance_canvas.winfo_width()) or 740
        h = int(self.performance_canvas.winfo_height()) or 210
        pad_x = 26
        pad_y = 24
        self.performance_canvas.create_line(pad_x, h - pad_y, w - pad_x, h - pad_y, fill="#284016")
        self.performance_canvas.create_line(pad_x, pad_y, pad_x, h - pad_y, fill="#284016")

        if not points:
            return

        max_value = max(max(points), 1)
        step = (w - pad_x * 2) / max(1, len(points) - 1)
        coords: list[float] = []
        for idx, val in enumerate(points):
            x = pad_x + idx * step
            y = h - pad_y - ((val / max_value) * (h - pad_y * 2))
            coords.extend([x, y])
        if len(coords) >= 4:
            self.performance_canvas.create_line(*coords, fill=COLOR_ACID, width=3, smooth=True)
        for i in range(0, len(coords), 2):
            self.performance_canvas.create_oval(
                coords[i] - 3,
                coords[i + 1] - 3,
                coords[i] + 3,
                coords[i + 1] + 3,
                fill=COLOR_ACID_HOVER,
                outline="",
            )

    def _pick_config(self) -> None:
        file_path = filedialog.askopenfilename(filetypes=[("YAML", "*.yaml *.yml"), ("All files", "*.*")])
        if file_path:
            self.config_path.set(file_path)
            self._refresh_config_preview()

    def _clear_boxes(self) -> None:
        self._fill_textbox(self.media_box, [])
        self._fill_textbox(self.captions_box, [])
        self._fill_textbox(self.schedule_box, [])
        self._draw_performance_chart([])
        self.session_file_var.set("No session file")
        self.proxy_enabled_var.set(False)
        self.proxy_server_var.set("")
        self.proxy_username_var.set("")
        self.proxy_password_var.set("")
        self.neuro_min_likes_var.set("0")
        self.neuro_min_comments_var.set("0")

    def _log(self, text: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert("end", text + "\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _render_jobs(self) -> None:
        if not hasattr(self, "jobs_box"):
            return
        lines = []
        for job in self._jobs:
            started = job.get("started_at", "-")
            finished = job.get("finished_at", "-")
            error = job.get("error", "")
            suffix = f" | {error}" if error else ""
            lines.append(
                f"{job['id']} | {job['status']} | {job['title']} | started: {started} | finished: {finished}{suffix}"
            )
        content = "\n".join(lines) if lines else "Queue is empty."
        self.jobs_box.configure(state="normal")
        self.jobs_box.delete("1.0", "end")
        self.jobs_box.insert("1.0", content)
        self.jobs_box.configure(state="disabled")

    def _clear_finished_jobs(self) -> None:
        self._jobs = [job for job in self._jobs if job["status"] in {"queued", "running"}]
        self._render_jobs()

    def _enqueue_async_job(
        self,
        coro_factory: Callable[[], Coroutine[Any, Any, Any]],
        title: str,
        on_success: Callable[[Any], None] | None = None,
    ) -> None:
        self._job_counter += 1
        job_id = f"J{self._job_counter:04d}"
        self._jobs.append(
            {
                "id": job_id,
                "title": title,
                "status": "queued",
                "started_at": "-",
                "finished_at": "-",
                "error": "",
                "coro_factory": coro_factory,
                "on_success": on_success,
            }
        )
        self._render_jobs()
        self._log(f"[QUEUED] {title} ({job_id})")
        self._start_next_job()

    def _start_next_job(self) -> None:
        if self._active_job_id is not None:
            return
        next_job = next((job for job in self._jobs if job["status"] == "queued"), None)
        if next_job is None:
            self._set_busy(False, "Idle")
            return

        next_job["status"] = "running"
        next_job["started_at"] = _now_local()
        self._active_job_id = str(next_job["id"])
        self._render_jobs()
        self._set_busy(True, f"Running: {next_job['title']}")

        def worker() -> None:
            try:
                result = asyncio.run(next_job["coro_factory"]())
                self.root.after(0, self._finish_job, str(next_job["id"]), result, "")
            except Exception as exc:  # noqa: BLE001
                self.root.after(0, self._finish_job, str(next_job["id"]), None, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_job(self, job_id: str, result: Any, error_text: str) -> None:
        target = next((job for job in self._jobs if job["id"] == job_id), None)
        if target is None:
            return

        target["finished_at"] = _now_local()
        if error_text:
            target["status"] = "failed"
            target["error"] = error_text
            self._log(f"[ERROR] {target['title']} ({job_id}): {error_text}")
        else:
            target["status"] = "done"
            self._log(f"[DONE] {target['title']} ({job_id})")
            if isinstance(result, list):
                for line in result:
                    self._log(str(line))
            elif result:
                self._log(str(result))

            callback = target.get("on_success")
            if callback is not None:
                callback(result)

        self._active_job_id = None
        self._render_jobs()
        self._start_next_job()

    def _run_async_job(
        self,
        coro_factory: Callable[[], Coroutine[Any, Any, Any]],
        title: str,
        on_success: Callable[[Any], None] | None = None,
    ) -> None:
        self._enqueue_async_job(coro_factory, title, on_success=on_success)

    def _on_check_ollama(self) -> None:
        if self._app_cfg is None:
            self._log("Config is not loaded.")
            return
        app_cfg = self._app_cfg

        async def job() -> str:
            client = LLMClient(
                provider=app_cfg.llm_provider,
                api_url=app_cfg.llm_api_url,
                model=app_cfg.llm_model,
            )
            ok = await client.healthcheck()
            if not ok:
                return "LLM endpoint is unreachable (check OPENROUTER_API_KEY)."
            sample = await client.generate_comment("I just posted a huge update thread")
            return f"LLM OK. Sample reply: {sample}"

        self._run_async_job(job, "LLM healthcheck")

    def _on_open_add_account_wizard(self) -> None:
        dialog = AccountWizardDialog(self.root, proxy_names=sorted(self._proxies.keys()))
        payload = dialog.show()
        if payload is None:
            return

        config_file = self._resolve_runtime_path(self.config_path.get())
        account_id = str(payload["id"])
        session_file = str(payload.get("session_file", "")).strip()
        connect_now = bool(payload.get("connect_now", False))

        try:
            add_account_to_config(config_file, payload)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Cannot add account", str(exc))
            return

        self._refresh_config_preview()
        self._select_account(account_id)
        self._log(f"Account added: {account_id}")

        if session_file:
            try:
                self._import_session_for_account(account_id, Path(session_file))
            except Exception as exc:  # noqa: BLE001
                messagebox.showerror("Session import failed", str(exc))
                self._log(f"[ERROR] Session import failed for {account_id}: {exc}")
                return
            self._log(f"Session imported for {account_id}.")
            return

        if connect_now:
            self._connect_account(account_id)

    def _import_session_for_account(self, account_id: str, source_file: Path) -> None:
        payload = json.loads(source_file.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("Session JSON root must be an object.")

        sessions_dir = self._sessions_dir()
        sessions_dir.mkdir(parents=True, exist_ok=True)
        destination = sessions_dir / f"{account_id}.json"
        if source_file.resolve() != destination.resolve():
            shutil.copy2(source_file, destination)
        self.cabinet_store.set_session_state_file(account_id, source_file)
        self.cabinet_store.mark_connected(account_id, True)
        self._refresh_selected_cabinet()
        self._render_account_sidebar()
        self._log(f"Session file copied: {destination}")

    def _on_import_cookies_for_selected(self) -> None:
        account_id = self.selected_account_id.get()
        if not account_id:
            messagebox.showwarning("No account", "Select account first.")
            return
        file_path = filedialog.askopenfilename(
            title="Select cookies/storage_state JSON",
            filetypes=[("JSON", "*.json"), ("All files", "*.*")],
        )
        if not file_path:
            return
        try:
            self._import_session_for_account(account_id, Path(file_path))
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Import failed", str(exc))
            self._log(f"[ERROR] Import cookies failed for {account_id}: {exc}")
            return
        self._log(f"Cookies/session imported for {account_id}.")

    def _on_save_connection_profile(self) -> None:
        account_id = self.selected_account_id.get()
        if not account_id:
            messagebox.showwarning("No account", "Select account first.")
            return

        enabled = bool(self.proxy_enabled_var.get())
        server = self.proxy_server_var.get().strip()
        if enabled and not server:
            messagebox.showwarning("Missing proxy", "Proxy server is required when custom proxy is enabled.")
            return
        self.cabinet_store.set_proxy_profile(
            account_id,
            enabled=enabled,
            server=server,
            username=self.proxy_username_var.get(),
            password=self.proxy_password_var.get(),
        )
        self._refresh_selected_cabinet()
        self._log(f"Connection profile saved for {account_id}.")

    def _on_clear_connection_profile(self) -> None:
        account_id = self.selected_account_id.get()
        if not account_id:
            messagebox.showwarning("No account", "Select account first.")
            return
        self.cabinet_store.set_proxy_profile(
            account_id,
            enabled=False,
            server="",
            username="",
            password="",
        )
        self._refresh_selected_cabinet()
        self._log(f"Connection profile cleared for {account_id}.")

    def _resolve_proxy_for_account(self, account: AccountConfig) -> ProxyConfig | None:
        profile = self.cabinet_store.get_proxy_profile(account.account_id)
        if profile["enabled"] and profile["server"]:
            return ProxyConfig(
                name=f"{account.account_id}_custom",
                server=profile["server"],
                username=profile["username"],
                password=profile["password"],
            )
        if account.proxy_name:
            return self._proxies.get(account.proxy_name)
        return None

    def _connect_account(self, account_id: str) -> None:
        if self._app_cfg is None:
            self._log("Config is not loaded.")
            return

        target = next((acc for acc in self._accounts if acc.account_id == account_id), None)
        if target is None:
            messagebox.showerror("Config mismatch", f"Account {account_id} is missing in config.")
            return

        async def job() -> str:
            proxy = self._resolve_proxy_for_account(target)
            async with BrowserGateway(self._app_cfg, self._sessions_dir()) as gateway:
                return await gateway.run_account_once(target, proxy)

        def on_success(_: Any) -> None:
            session_path = self._sessions_dir() / f"{account_id}.json"
            if session_path.exists():
                self.cabinet_store.set_session_state_file(account_id, session_path)
            self.cabinet_store.mark_connected(account_id, True)
            self._refresh_selected_cabinet()
            self._render_account_sidebar()

        self._run_async_job(job, f"Connect account {account_id}", on_success=on_success)

    def _on_add_account(self) -> None:
        account_id = self.selected_account_id.get()
        if not account_id:
            messagebox.showwarning("No account", "Select account first.")
            return
        self._connect_account(account_id)

    def _on_delete_account(self, account_id: str) -> None:
        if self._active_job_id is not None:
            messagebox.showwarning(
                "Job running",
                "Wait until the current job is finished before deleting an account.",
            )
            return

        approved = messagebox.askyesno(
            "Delete account",
            (
                f"Delete account '{account_id}'?\n\n"
                "This will remove:\n"
                "- account block from UI\n"
                "- account entry from app config\n"
                "- cabinet files and local session JSON\n\n"
                "Continue?"
            ),
        )
        if not approved:
            return

        try:
            config_removed = remove_account_from_config(
                self._resolve_runtime_path(self.config_path.get()),
                account_id,
            )
            cabinet_removed = self.cabinet_store.remove_account(account_id)

            session_path = self._sessions_dir() / f"{account_id}.json"
            if session_path.exists():
                session_path.unlink()

            if self.selected_account_id.get() == account_id:
                self.selected_account_id.set("")

            self._refresh_config_preview()
            self._log(
                f"Account deleted: {account_id} "
                f"(config_removed={config_removed}, cabinet_removed={cabinet_removed})"
            )
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Delete failed", str(exc))
            self._log(f"[ERROR] Failed to delete account {account_id}: {exc}")

    def _on_run_batch(self) -> None:
        if self._app_cfg is None:
            self._log("Config is not loaded.")
            return

        connected_ids = {item["id"] for item in self.cabinet_store.list_accounts() if item["connected"]}
        accounts = [item for item in self._accounts if item.account_id in connected_ids]

        async def job() -> list[str]:
            if not accounts:
                return ["No connected accounts. Connect at least one cabinet first."]
            results: list[str] = []
            async with BrowserGateway(self._app_cfg, self._sessions_dir()) as gateway:
                for account in accounts:
                    proxy = self._resolve_proxy_for_account(account)
                    result = await gateway.run_account_once(account, proxy)
                    results.append(result)
            return results

        self._run_async_job(job, "Connected accounts batch")

    def _on_prepare_media(self) -> None:
        src = Path(self.media_in_path.get())
        dst = Path(self.media_out_path.get())
        if not src.exists():
            messagebox.showerror("Missing input", f"File not found: {src}")
            return

        out = prepare_image_variant(src_path=src, dst_path=dst)
        self._log(f"Media saved: {out}")

    def _on_upload_media(self) -> None:
        account_id = self.selected_account_id.get()
        if not account_id:
            messagebox.showwarning("No account", "Select account first.")
            return

        files = filedialog.askopenfilenames(
            title="Select media files",
            filetypes=[("Media", "*.jpg *.jpeg *.png *.mp4 *.mov"), ("All files", "*.*")],
        )
        if not files:
            return
        for path_str in files:
            dst = self.cabinet_store.append_media_file(account_id, Path(path_str))
            self._log(f"Media uploaded for {account_id}: {dst}")
        self._refresh_selected_cabinet()

    def _on_upload_captions(self) -> None:
        account_id = self.selected_account_id.get()
        if not account_id:
            messagebox.showwarning("No account", "Select account first.")
            return

        file_path = filedialog.askopenfilename(
            title="Select captions/signatures file",
            filetypes=[("Text/CSV", "*.txt *.csv *.md"), ("All files", "*.*")],
        )
        if not file_path:
            return
        dst = self.cabinet_store.append_captions_file(account_id, Path(file_path))
        self._log(f"Captions file uploaded for {account_id}: {dst}")
        self._refresh_selected_cabinet()

    def _on_upload_tone(self) -> None:
        account_id = self.selected_account_id.get()
        if not account_id:
            messagebox.showwarning("No account", "Select account first.")
            return

        file_path = filedialog.askopenfilename(
            title="Select tone-of-voice instruction file",
            filetypes=[("Documents", "*.txt *.md *.pdf *.docx"), ("All files", "*.*")],
        )
        if not file_path:
            return
        dst = self.cabinet_store.set_tone_file(account_id, Path(file_path))
        self._log(f"Tone file uploaded for {account_id}: {dst}")
        self._refresh_selected_cabinet()

    def _on_add_schedule(self) -> None:
        account_id = self.selected_account_id.get()
        if not account_id:
            messagebox.showwarning("No account", "Select account first.")
            return

        at_time = self.schedule_time_var.get().strip()
        task = self.schedule_task_var.get().strip()
        if len(at_time) != 5 or ":" not in at_time:
            messagebox.showwarning("Invalid time", "Use HH:MM format.")
            return
        if not task:
            messagebox.showwarning("Empty task", "Provide task description for LLM.")
            return

        self.cabinet_store.add_schedule(account_id, at_time=at_time, llm_task=task)
        self._log(f"Schedule added for {account_id}: {at_time} -> {task}")
        self._refresh_selected_cabinet()
        self._render_account_sidebar()

    def _on_save_neurocomment_filters(self) -> None:
        account_id = self.selected_account_id.get()
        if not account_id:
            messagebox.showwarning("No account", "Select account first.")
            return

        likes_raw = self.neuro_min_likes_var.get().strip()
        comments_raw = self.neuro_min_comments_var.get().strip()
        try:
            min_likes = int(likes_raw)
            min_comments = int(comments_raw)
        except ValueError:
            messagebox.showwarning("Invalid values", "Min likes and Min comments must be integers.")
            return

        if min_likes < 0 or min_comments < 0:
            messagebox.showwarning("Invalid values", "Values must be >= 0.")
            return

        self.cabinet_store.set_neurocomment_filters(
            account_id,
            min_likes=min_likes,
            min_comments=min_comments,
        )
        self._refresh_selected_cabinet()
        self._log(
            f"Neurocomment filters saved for {account_id}: "
            f"likes>={min_likes}, comments>={min_comments}"
        )

    @staticmethod
    def _post_matches_neurocomment_filters(
        post_likes: int,
        post_comments: int,
        min_likes: int,
        min_comments: int,
    ) -> bool:
        return post_likes >= min_likes and post_comments >= min_comments

    def run(self) -> None:
        self.root.mainloop()


def _primary_btn() -> dict[str, Any]:
    return {
        "fg_color": COLOR_ACID,
        "hover_color": COLOR_ACID_HOVER,
        "text_color": "#020202",
        "corner_radius": 12,
        "border_width": 2,
        "border_color": "#BCFF66",
        "font": ctk.CTkFont(size=14, weight="bold"),
    }


def _secondary_btn() -> dict[str, Any]:
    return {
        "fg_color": "#1a1a1a",
        "hover_color": "#242424",
        "text_color": COLOR_ACID,
        "corner_radius": 12,
        "border_width": 2,
        "border_color": "#2e2e2e",
        "font": ctk.CTkFont(size=13, weight="bold"),
    }


def _danger_btn() -> dict[str, Any]:
    return {
        "fg_color": "#2b1111",
        "hover_color": "#401717",
        "text_color": "#ff8181",
        "corner_radius": 12,
        "border_width": 2,
        "border_color": "#5f1d1d",
        "font": ctk.CTkFont(size=12, weight="bold"),
    }


def _now_local() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

