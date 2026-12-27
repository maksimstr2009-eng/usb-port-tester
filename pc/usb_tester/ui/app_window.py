"""Main dark Tkinter application window for USB Port & Cable Tester v2.0."""

from __future__ import annotations

import threading
import tkinter as tk
import webbrowser
from tkinter import ttk

from ..config import TRANSPORT_BLUETOOTH, TRANSPORT_USB_ADB, TRANSPORT_WIFI
from ..i18n import I18N, LANG_EN, LANG_UK
from ..line_diagnostics import SideObservation
from ..test_engine import DiagnosticEngine, EngineState
from .history_tab import HistoryTab
from .live_graph import LiveGraph
from .pin_map_widget import PinMapWidget
from .qr_dialog import ConnectDialog
from .usbc_diagram import UsbCDiagramWidget
from .theme import (
    ACCENT,
    BG_CARD,
    BG_CARD_ALT,
    BG_DARK,
    BG_INPUT,
    BORDER,
    CYAN,
    FAIL_BG,
    FAIL_FG,
    FONT_BIG_NUM,
    FONT_BODY,
    FONT_BODY_BOLD,
    FONT_H2,
    FONT_MONO,
    FONT_SMALL,
    FONT_TITLE,
    INFO_FG,
    OK_BG,
    OK_FG,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    WARN_BG,
    WARN_FG,
    apply_dark_theme,
    level_colors,
)


class AppWindow:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.i18n = I18N(LANG_UK)
        self.engine = DiagnosticEngine(self.i18n)
        self._last_state: EngineState = self.engine.state
        self._toast_after_id: str | None = None

        apply_dark_theme(root)
        root.title(self.i18n.t("app_title"))
        root.geometry("1120x780")
        root.minsize(980, 680)

        self._build_header()
        self._build_update_banner()
        self._build_verdict_banner()
        self._build_notebook()
        self._build_status_bar()

        self.i18n.add_listener(lambda _lang: self.root.after(0, self._retranslate_all))
        self.engine.add_listener(self._on_engine_state)

        self._retranslate_all()
        self._render_state(self.engine.state)
        self.engine.start()
        root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------------- Header ----------------
    def _build_header(self) -> None:
        hdr = tk.Frame(self.root, bg=BG_CARD, padx=14, pady=10, highlightbackground=BORDER, highlightthickness=1)
        hdr.pack(fill="x", padx=10, pady=(10, 6))

        left = tk.Frame(hdr, bg=BG_CARD)
        left.pack(side="left", fill="y")
        self.lbl_title = tk.Label(left, text="", bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_TITLE)
        self.lbl_title.pack(anchor="w")
        self.lbl_subtitle = tk.Label(left, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=FONT_SMALL)
        self.lbl_subtitle.pack(anchor="w")

        right = tk.Frame(hdr, bg=BG_CARD)
        right.pack(side="right", fill="y")

        # Top row of right: status pill + UA | EN toggle
        top_r = tk.Frame(right, bg=BG_CARD)
        top_r.pack(anchor="e", pady=(0, 6))

        self.lbl_conn_badge = tk.Label(
            top_r, text="", bg=BG_INPUT, fg=TEXT_SECONDARY, font=FONT_BODY_BOLD, padx=10, pady=3
        )
        self.lbl_conn_badge.pack(side="left", padx=(0, 8))

        self.lbl_grade_badge = tk.Label(
            top_r, text="—", bg=BG_INPUT, fg=INFO_FG, font=("Segoe UI", 10, "bold"), padx=10, pady=3
        )
        self.lbl_grade_badge.pack(side="left", padx=(0, 8))

        self.btn_sound = tk.Button(
            top_r,
            text="",
            command=self._toggle_sound,
            relief="flat",
            bd=0,
            bg=BG_INPUT,
            fg=OK_FG,
            padx=8,
            pady=2,
            font=FONT_SMALL,
            cursor="hand2",
        )
        self.btn_sound.pack(side="left", padx=(0, 8))

        self.btn_uk = tk.Button(
            top_r,
            text="UA",
            command=lambda: self.i18n.set_lang(LANG_UK),
            relief="flat",
            bd=0,
            padx=8,
            pady=2,
            font=FONT_BODY_BOLD,
            cursor="hand2",
        )
        self.btn_uk.pack(side="left", padx=(0, 2))
        self.btn_en = tk.Button(
            top_r,
            text="EN",
            command=lambda: self.i18n.set_lang(LANG_EN),
            relief="flat",
            bd=0,
            padx=8,
            pady=2,
            font=FONT_BODY_BOLD,
            cursor="hand2",
        )
        self.btn_en.pack(side="left")

        # Bottom row of right: action buttons
        btn_r = tk.Frame(right, bg=BG_CARD)
        btn_r.pack(anchor="e")

        self.btn_connect = ttk.Button(btn_r, text="", style="Accent.TButton", command=self._open_connect_dialog)
        self.btn_connect.pack(side="left", padx=3)

        self.btn_copy_svc = ttk.Button(btn_r, text="", style="Secondary.TButton", command=self._copy_for_service)
        self.btn_copy_svc.pack(side="left", padx=3)

        self.btn_html_report = ttk.Button(btn_r, text="", style="Secondary.TButton", command=self._open_html_report)
        self.btn_html_report.pack(side="left", padx=3)

        self.btn_install_apk = ttk.Button(btn_r, text="", style="Secondary.TButton", command=self._install_apk)
        self.btn_install_apk.pack(side="left", padx=3)

        self.btn_auto = ttk.Button(btn_r, text="", style="Secondary.TButton", command=self.engine.run_full_auto_test)
        self.btn_auto.pack(side="left", padx=3)

        self.btn_refresh = ttk.Button(btn_r, text="", style="Secondary.TButton", command=self.engine.refresh_now)
        self.btn_refresh.pack(side="left", padx=(3, 0))

    def _build_update_banner(self) -> None:
        self.update_banner = tk.Frame(self.root, bg=ACCENT, padx=12, pady=4, cursor="hand2")
        self.lbl_update_banner = tk.Label(
            self.update_banner, text="", bg=ACCENT, fg="#FFFFFF", font=FONT_BODY_BOLD, cursor="hand2"
        )
        self.lbl_update_banner.pack()
        self.update_banner.bind("<Button-1>", lambda _e: self._open_update_url())
        self.lbl_update_banner.bind("<Button-1>", lambda _e: self._open_update_url())

    # ---------------- Verdict Banner ----------------
    def _build_verdict_banner(self) -> None:
        self.verdict_outer = tk.Frame(self.root, bg=BORDER, padx=1, pady=1)
        self.verdict_outer.pack(fill="x", padx=10, pady=(0, 6))

        self.verdict_box = tk.Frame(self.verdict_outer, bg=BG_CARD, padx=14, pady=9)
        self.verdict_box.pack(fill="x")

        top = tk.Frame(self.verdict_box, bg=BG_CARD)
        top.pack(fill="x")
        self.verdict_top = top

        self.lbl_v_badge = tk.Label(top, text="INFO", font=("Segoe UI", 9, "bold"), padx=8, pady=2)
        self.lbl_v_badge.pack(side="left", padx=(0, 10))

        self.lbl_v_title = tk.Label(top, text="", bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_H2, anchor="w")
        self.lbl_v_title.pack(side="left", fill="x", expand=True)

        self.lbl_v_sum = tk.Label(self.verdict_box, text="", bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_BODY, anchor="w", justify="left")
        self.lbl_v_sum.pack(fill="x", pady=(4, 1))

        self.lbl_v_cause = tk.Label(self.verdict_box, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=FONT_SMALL, anchor="w", justify="left")
        self.lbl_v_cause.pack(fill="x")

    # ---------------- Notebook (6 Tabs) ----------------
    def _build_notebook(self) -> None:
        self.nb = ttk.Notebook(self.root)
        self.nb.pack(fill="both", expand=True, padx=10, pady=(0, 6))

        self.tab_pinmap = tk.Frame(self.nb, bg=BG_DARK)
        self.tab_passport = tk.Frame(self.nb, bg=BG_DARK)
        self.tab_pc_ports = tk.Frame(self.nb, bg=BG_DARK)
        self.tab_speed = tk.Frame(self.nb, bg=BG_DARK)
        self.tab_wiggle = tk.Frame(self.nb, bg=BG_DARK)
        self.tab_history = HistoryTab(self.nb, self.engine, self.i18n, self._show_toast)

        self.nb.add(self.tab_pinmap, text="")
        self.nb.add(self.tab_passport, text="")
        self.nb.add(self.tab_pc_ports, text="")
        self.nb.add(self.tab_speed, text="")
        self.nb.add(self.tab_wiggle, text="")
        self.nb.add(self.tab_history, text="")

        self._build_tab_pinmap()
        self._build_tab_passport()
        self._build_tab_pc_ports()
        self._build_tab_speed()
        self._build_tab_wiggle()

    # --- Tab 1: USB-C 24-Pin Diagram, Pin Map & Problematic Port Wizard ---
    def _build_tab_pinmap(self) -> None:
        wrap = tk.Frame(self.tab_pinmap, bg=BG_DARK, padx=8, pady=6)
        wrap.pack(fill="both", expand=True)

        self.usbc_diagram = UsbCDiagramWidget(wrap, self.i18n)
        self.usbc_diagram.pack(fill="x", padx=5, pady=(0, 6))

        self.lbl_pinmap_title = tk.Label(wrap, text="", bg=BG_DARK, fg=TEXT_PRIMARY, font=FONT_H2, anchor="w")
        self.lbl_pinmap_title.pack(fill="x", padx=5)
        self.lbl_pinmap_hint = tk.Label(wrap, text="", bg=BG_DARK, fg=TEXT_SECONDARY, font=FONT_SMALL, anchor="w")
        self.lbl_pinmap_hint.pack(fill="x", padx=5, pady=(0, 4))

        self.pin_map = PinMapWidget(wrap, self.i18n)
        self.pin_map.pack(fill="x")

        # Wizard Card
        wiz = tk.Frame(wrap, bg=BG_CARD, padx=14, pady=12, highlightbackground=BORDER, highlightthickness=1)
        wiz.pack(fill="both", expand=True, padx=5, pady=(10, 2))

        self.lbl_wiz_title = tk.Label(wiz, text="", bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_H2, anchor="w")
        self.lbl_wiz_title.pack(fill="x")

        self.lbl_wiz_instr = tk.Label(
            wiz, text="", bg=BG_INPUT, fg=INFO_FG, font=FONT_BODY_BOLD, anchor="w", justify="left", padx=10, pady=8, wraplength=980
        )
        self.lbl_wiz_instr.pack(fill="x", pady=(6, 8))

        btn_row = tk.Frame(wiz, bg=BG_CARD)
        btn_row.pack(fill="x", pady=(0, 8))
        self.btn_wiz_primary = ttk.Button(btn_row, text="", style="Accent.TButton", command=self._on_wiz_primary)
        self.btn_wiz_primary.pack(side="left", padx=(0, 8))
        self.btn_wiz_skip = ttk.Button(btn_row, text="", style="Secondary.TButton", command=self.engine.skip_wizard_wiggle)
        self.btn_wiz_skip.pack(side="left", padx=(0, 8))
        self.btn_wiz_reset = ttk.Button(btn_row, text="", style="Secondary.TButton", command=self.engine.reset_wizard)
        self.btn_wiz_reset.pack(side="left")

        # Side A vs Side B Comparison Table
        tbl = tk.Frame(wiz, bg=BG_CARD)
        tbl.pack(fill="both", expand=True)
        tbl.grid_columnconfigure(0, weight=3)
        tbl.grid_columnconfigure(1, weight=4)
        tbl.grid_columnconfigure(2, weight=4)

        self.wiz_hdr_metric = tk.Label(tbl, text="", bg=BG_CARD_ALT, fg=TEXT_SECONDARY, font=FONT_BODY_BOLD, anchor="w", padx=8, pady=5)
        self.wiz_hdr_a = tk.Label(tbl, text="", bg=BG_CARD_ALT, fg=TEXT_SECONDARY, font=FONT_BODY_BOLD, anchor="w", padx=8, pady=5)
        self.wiz_hdr_b = tk.Label(tbl, text="", bg=BG_CARD_ALT, fg=TEXT_SECONDARY, font=FONT_BODY_BOLD, anchor="w", padx=8, pady=5)
        self.wiz_hdr_metric.grid(row=0, column=0, sticky="ew", padx=1, pady=1)
        self.wiz_hdr_a.grid(row=0, column=1, sticky="ew", padx=1, pady=1)
        self.wiz_hdr_b.grid(row=0, column=2, sticky="ew", padx=1, pady=1)

        self._wiz_rows: dict[str, tuple[tk.Label, tk.Label, tk.Label]] = {}
        row_keys = ("wiz_m_vbus", "wiz_m_usb_state", "wiz_m_win_status", "wiz_m_speed", "wiz_m_errors")
        for r_i, rk in enumerate(row_keys, start=1):
            l_m = tk.Label(tbl, text="", bg=BG_INPUT, fg=TEXT_SECONDARY, font=FONT_SMALL, anchor="w", padx=8, pady=5)
            l_a = tk.Label(tbl, text="—", bg=BG_INPUT, fg=TEXT_PRIMARY, font=FONT_MONO, anchor="w", padx=8, pady=5)
            l_b = tk.Label(tbl, text="—", bg=BG_INPUT, fg=TEXT_PRIMARY, font=FONT_MONO, anchor="w", padx=8, pady=5)
            l_m.grid(row=r_i, column=0, sticky="ew", padx=1, pady=1)
            l_a.grid(row=r_i, column=1, sticky="ew", padx=1, pady=1)
            l_b.grid(row=r_i, column=2, sticky="ew", padx=1, pady=1)
            self._wiz_rows[rk] = (l_m, l_a, l_b)

    # --- Tab 2: Passport & Power ---
    def _build_tab_passport(self) -> None:
        wrap = tk.Frame(self.tab_passport, bg=BG_DARK, padx=8, pady=8)
        wrap.pack(fill="both", expand=True)

        top = tk.Frame(wrap, bg=BG_DARK)
        top.pack(fill="x")
        top.grid_columnconfigure(0, weight=1, uniform="pass")
        top.grid_columnconfigure(1, weight=1, uniform="pass")

        # Left card: PC USB Port
        pc_card = tk.Frame(top, bg=BG_CARD, padx=12, pady=10, highlightbackground=BORDER, highlightthickness=1)
        pc_card.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.lbl_sec_pc = tk.Label(pc_card, text="", bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_H2, anchor="w")
        self.lbl_sec_pc.pack(fill="x", pady=(0, 6))
        self._pc_kv: dict[str, tuple[tk.Label, tk.Label]] = {}
        pc_keys = (
            "lbl_vendor_model",
            "lbl_vid_pid",
            "lbl_pc_port",
            "lbl_link_speed",
            "lbl_port_status",
            "lbl_ucsi_host",
            "lbl_max_power",
            "lbl_interfaces",
            "lbl_disconnects",
        )
        for k in pc_keys:
            row = tk.Frame(pc_card, bg=BG_CARD)
            row.pack(fill="x", pady=1)
            lk = tk.Label(row, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=FONT_SMALL, width=25, anchor="w")
            lk.pack(side="left")
            lv = tk.Label(row, text="—", bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_BODY_BOLD, anchor="w")
            lv.pack(side="left", fill="x", expand=True)
            self._pc_kv[k] = (lk, lv)

        # Right card: Phone & Samsung
        ph_card = tk.Frame(top, bg=BG_CARD, padx=12, pady=10, highlightbackground=BORDER, highlightthickness=1)
        ph_card.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
        self.lbl_sec_ph = tk.Label(ph_card, text="", bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_H2, anchor="w")
        self.lbl_sec_ph.pack(fill="x", pady=(0, 6))
        self._ph_kv: dict[str, tuple[tk.Label, tk.Label]] = {}
        ph_keys = (
            "lbl_transport",
            "lbl_android_ver",
            "lbl_usb_state",
            "lbl_usb_flaps",
            "lbl_charge_type",
            "lbl_charge_protocol",
            "lbl_voltage_sag",
            "lbl_temp_trend",
            "lbl_usb_funcs",
            "lbl_moisture",
            "lbl_otg_support",
        )
        for k in ph_keys:
            row = tk.Frame(ph_card, bg=BG_CARD)
            row.pack(fill="x", pady=1)
            lk = tk.Label(row, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=FONT_SMALL, width=27, anchor="w")
            lk.pack(side="left")
            lv = tk.Label(row, text="—", bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_BODY_BOLD, anchor="w")
            lv.pack(side="left", fill="x", expand=True)
            self._ph_kv[k] = (lk, lv)

        # Bottom card: Live Power Metrics + Graph
        pwr_card = tk.Frame(wrap, bg=BG_CARD, padx=12, pady=10, highlightbackground=BORDER, highlightthickness=1)
        pwr_card.pack(fill="both", expand=True, pady=(10, 0))
        self.lbl_sec_pwr = tk.Label(pwr_card, text="", bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_H2, anchor="w")
        self.lbl_sec_pwr.pack(fill="x", pady=(0, 6))

        metrics = tk.Frame(pwr_card, bg=BG_CARD)
        metrics.pack(fill="x", pady=(0, 8))
        self._pwr_tiles: dict[str, tuple[tk.Label, tk.Label]] = {}
        for idx, mk in enumerate(("lbl_current", "lbl_voltage", "lbl_power", "lbl_temp", "lbl_battery", "lbl_stability")):
            metrics.grid_columnconfigure(idx, weight=1, uniform="pwr")
            box = tk.Frame(metrics, bg=BG_INPUT, padx=8, pady=6, highlightbackground=BORDER, highlightthickness=1)
            box.grid(row=0, column=idx, sticky="ew", padx=3)
            lm = tk.Label(box, text="", bg=BG_INPUT, fg=TEXT_SECONDARY, font=FONT_SMALL)
            lm.pack(anchor="w")
            lv = tk.Label(box, text="—", bg=BG_INPUT, fg=OK_FG, font=FONT_BIG_NUM)
            lv.pack(anchor="w")
            self._pwr_tiles[mk] = (lm, lv)

        self.power_graph = LiveGraph(pwr_card, title="", unit="mA", line_color=OK_FG, height=118)
        self.power_graph.pack(fill="both", expand=True)

        # v3.0 Power & Thermal Stress Test Bar
        sbar = tk.Frame(pwr_card, bg=BG_CARD, pady=6)
        sbar.pack(fill="x")
        self.lbl_stress_title = tk.Label(sbar, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=FONT_BODY_BOLD)
        self.lbl_stress_title.pack(side="left", padx=(0, 8))
        self.btn_stress_1m = ttk.Button(sbar, text="", style="Secondary.TButton", command=lambda: self.engine.start_power_stress(1))
        self.btn_stress_1m.pack(side="left", padx=2)
        self.btn_stress_3m = ttk.Button(sbar, text="", style="Secondary.TButton", command=lambda: self.engine.start_power_stress(3))
        self.btn_stress_3m.pack(side="left", padx=2)
        self.btn_stress_5m = ttk.Button(sbar, text="", style="Secondary.TButton", command=lambda: self.engine.start_power_stress(5))
        self.btn_stress_5m.pack(side="left", padx=2)
        self.btn_stress_stop = ttk.Button(sbar, text="", style="Secondary.TButton", command=self.engine.stop_power_stress)
        self.btn_stress_stop.pack(side="left", padx=(6, 10))
        self.lbl_stress_status = tk.Label(sbar, text="", bg=BG_CARD, fg=INFO_FG, font=FONT_SMALL, anchor="w")
        self.lbl_stress_status.pack(side="left", fill="x", expand=True)

    # --- Tab 3: All PC USB Ports & Event Log ---
    def _build_tab_pc_ports(self) -> None:
        wrap = tk.Frame(self.tab_pc_ports, bg=BG_DARK, padx=10, pady=10)
        wrap.pack(fill="both", expand=True)

        self.lbl_pc_ports_title = tk.Label(wrap, text="", bg=BG_DARK, fg=TEXT_PRIMARY, font=FONT_H2, anchor="w")
        self.lbl_pc_ports_title.pack(fill="x", pady=(0, 6))

        cols = ("hub", "vid", "name", "speed", "status", "ifaces")
        tree_wrap = tk.Frame(wrap, bg=BG_DARK)
        tree_wrap.pack(fill="both", expand=True)

        self.ports_tree = ttk.Treeview(tree_wrap, columns=cols, show="headings", height=11)
        vsb = ttk.Scrollbar(tree_wrap, orient="vertical", command=self.ports_tree.yview)
        self.ports_tree.configure(yscrollcommand=vsb.set)
        self.ports_tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        widths = {"hub": 210, "vid": 90, "name": 260, "speed": 170, "status": 210, "ifaces": 130}
        for c in cols:
            self.ports_tree.column(c, width=widths[c], anchor="w")
        self.ports_tree.tag_configure("err", background=FAIL_BG, foreground=FAIL_FG)
        self.ports_tree.tag_configure("phone", background=OK_BG, foreground=OK_FG)

        self.lbl_pc_events_title = tk.Label(wrap, text="", bg=BG_DARK, fg=TEXT_PRIMARY, font=FONT_H2, anchor="w")
        self.lbl_pc_events_title.pack(fill="x", pady=(10, 4))

        self.events_list = tk.Listbox(
            wrap,
            height=7,
            bg=BG_INPUT,
            fg=TEXT_PRIMARY,
            highlightthickness=1,
            highlightbackground=BORDER,
            font=FONT_MONO,
        )
        self.events_list.pack(fill="x")

    # --- Tab 4: USB Speed ---
    def _build_tab_speed(self) -> None:
        wrap = tk.Frame(self.tab_speed, bg=BG_DARK, padx=12, pady=12)
        wrap.pack(fill="both", expand=True)

        card = tk.Frame(wrap, bg=BG_CARD, padx=16, pady=14, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x")

        self.lbl_speed_desc = tk.Label(card, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=FONT_BODY, anchor="w", justify="left", wraplength=960)
        self.lbl_speed_desc.pack(fill="x", pady=(0, 10))

        ctrl = tk.Frame(card, bg=BG_CARD)
        ctrl.pack(fill="x", pady=(0, 10))
        self.lbl_speed_size = tk.Label(ctrl, text="", bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_BODY_BOLD)
        self.lbl_speed_size.pack(side="left", padx=(0, 8))
        self.speed_size_var = tk.IntVar(value=32)
        for mb in (16, 32, 64, 128):
            tk.Radiobutton(
                ctrl,
                text=f"{mb} MB",
                variable=self.speed_size_var,
                value=mb,
                bg=BG_CARD,
                fg=TEXT_PRIMARY,
                selectcolor=BG_INPUT,
                activebackground=BG_CARD,
                activeforeground=TEXT_PRIMARY,
                font=FONT_BODY,
            ).pack(side="left", padx=4)

        self.btn_speed_start = ttk.Button(
            ctrl,
            text="",
            style="Accent.TButton",
            command=lambda: self.engine.run_speed_test(self.speed_size_var.get()),
        )
        self.btn_speed_start.pack(side="right")

        self.speed_prog = ttk.Progressbar(card, mode="determinate", maximum=100)
        self.speed_prog.pack(fill="x", pady=(0, 6))
        self.lbl_speed_phase = tk.Label(card, text="", bg=BG_CARD, fg=INFO_FG, font=FONT_BODY_BOLD, anchor="w")
        self.lbl_speed_phase.pack(fill="x")

        # Result cards
        res_grid = tk.Frame(wrap, bg=BG_DARK)
        res_grid.pack(fill="x", pady=(12, 0))
        self._spd_tiles: dict[str, tuple[tk.Label, tk.Label]] = {}
        for i, k in enumerate(("speed_write_lbl", "speed_read_lbl", "speed_sha_lbl", "speed_crc_lbl", "speed_norm_lbl")):
            res_grid.grid_columnconfigure(i, weight=1, uniform="spd")
            box = tk.Frame(res_grid, bg=BG_CARD, padx=12, pady=12, highlightbackground=BORDER, highlightthickness=1)
            box.grid(row=0, column=i, sticky="nsew", padx=4)
            lt = tk.Label(box, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=FONT_SMALL)
            lt.pack(anchor="w")
            lv = tk.Label(box, text="—", bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_H2, wraplength=180, justify="left")
            lv.pack(anchor="w", pady=(6, 0))
            self._spd_tiles[k] = (lt, lv)

    # --- Tab 5: Wiggle Test ---
    def _build_tab_wiggle(self) -> None:
        wrap = tk.Frame(self.tab_wiggle, bg=BG_DARK, padx=12, pady=12)
        wrap.pack(fill="both", expand=True)

        card = tk.Frame(wrap, bg=BG_CARD, padx=14, pady=12, highlightbackground=BORDER, highlightthickness=1)
        card.pack(fill="x")

        self.lbl_wig_desc = tk.Label(card, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=FONT_BODY, anchor="w", justify="left", wraplength=960)
        self.lbl_wig_desc.pack(fill="x", pady=(0, 8))

        ctrl = tk.Frame(card, bg=BG_CARD)
        ctrl.pack(fill="x")
        self.lbl_wig_dur = tk.Label(ctrl, text="", bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_BODY_BOLD)
        self.lbl_wig_dur.pack(side="left", padx=(0, 8))
        self.wig_dur_var = tk.IntVar(value=15)
        self._wig_radios: list[tuple[tk.Radiobutton, int]] = []
        for sec in (10, 15, 30, 0):
            rb = tk.Radiobutton(
                ctrl,
                text=f"{sec}s" if sec else "Manual",
                variable=self.wig_dur_var,
                value=sec,
                bg=BG_CARD,
                fg=TEXT_PRIMARY,
                selectcolor=BG_INPUT,
                activebackground=BG_CARD,
                activeforeground=TEXT_PRIMARY,
                font=FONT_BODY,
            )
            rb.pack(side="left", padx=4)
            self._wig_radios.append((rb, sec))

        self.btn_wig_stop = ttk.Button(ctrl, text="", style="Secondary.TButton", command=self.engine.stop_wiggle_test)
        self.btn_wig_stop.pack(side="right", padx=(6, 0))
        self.btn_wig_start = ttk.Button(
            ctrl,
            text="",
            style="Accent.TButton",
            command=lambda: self.engine.start_wiggle_test(self.wig_dur_var.get()),
        )
        self.btn_wig_start.pack(side="right")

        self.lbl_wig_status = tk.Label(card, text="", bg=BG_CARD, fg=INFO_FG, font=FONT_BODY_BOLD, anchor="w")
        self.lbl_wig_status.pack(fill="x", pady=(8, 0))

        # 6 metric tiles
        mgrid = tk.Frame(wrap, bg=BG_DARK)
        mgrid.pack(fill="x", pady=10)
        self._wig_tiles: dict[str, tuple[tk.Label, tk.Label]] = {}
        w_keys = ("wiggle_packets", "wiggle_rtt", "wiggle_flaps", "wiggle_freezes", "wiggle_disc", "wiggle_dips")
        for i, wk in enumerate(w_keys):
            mgrid.grid_columnconfigure(i, weight=1, uniform="wig")
            box = tk.Frame(mgrid, bg=BG_CARD, padx=10, pady=10, highlightbackground=BORDER, highlightthickness=1)
            box.grid(row=0, column=i, sticky="nsew", padx=3)
            lt = tk.Label(box, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=FONT_SMALL)
            lt.pack(anchor="w")
            lv = tk.Label(box, text="0", bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_BIG_NUM)
            lv.pack(anchor="w", pady=(4, 0))
            self._wig_tiles[wk] = (lt, lv)

        self.rtt_graph = LiveGraph(wrap, title="", unit="ms", line_color=CYAN, height=175)
        self.rtt_graph.pack(fill="both", expand=True)

    # ---------------- Footer Status Bar ----------------
    def _build_status_bar(self) -> None:
        bar = tk.Frame(self.root, bg=BG_CARD, padx=12, pady=5, highlightbackground=BORDER, highlightthickness=1)
        bar.pack(fill="x", padx=10, pady=(0, 8))
        self.lbl_footer = tk.Label(bar, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=FONT_SMALL, anchor="w")
        self.lbl_footer.pack(side="left", fill="x", expand=True)

    # ---------------- Actions ----------------
    def _open_connect_dialog(self) -> None:
        ConnectDialog(self.root, self.engine, self.i18n)

    def _toggle_sound(self) -> None:
        self.engine.set_sound_muted(not self._last_state.sound_muted)

    def _open_html_report(self) -> None:
        self.engine.open_html_report()
        self._show_toast(self.i18n.t("toast_html_opened"), OK_FG)

    def _open_update_url(self) -> None:
        info = self._last_state.update_info
        if info and info.url:
            webbrowser.open(info.url)

    def _copy_for_service(self) -> None:
        text = self.engine.get_service_report()
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.root.update_idletasks()
        self._show_toast(self.i18n.t("toast_copied_service"), OK_FG)

    def _install_apk(self) -> None:
        self._show_toast(self.i18n.t("apk_installing"), INFO_FG)

        def _job():
            ok, msg = self.engine.install_apk()
            self.root.after(0, lambda: self._show_toast(msg, OK_FG if ok else FAIL_FG))
        threading.Thread(target=_job, daemon=True).start()

    def _on_wiz_primary(self) -> None:
        step = self._last_state.wizard_step
        if step in ("idle", "done"):
            self.engine.start_wizard()
        elif step == "step_a":
            self.engine.capture_side_a()
        elif step == "step_b":
            self.engine.capture_side_b()

    def _show_toast(self, msg: str, color: str = TEXT_PRIMARY) -> None:
        self.lbl_footer.configure(text=msg, fg=color)
        if self._toast_after_id:
            try:
                self.root.after_cancel(self._toast_after_id)
            except Exception:
                pass
        self._toast_after_id = self.root.after(
            6000, lambda: self.lbl_footer.configure(text=self.i18n.t("log_info_ready"), fg=TEXT_SECONDARY)
        )

    def _on_close(self) -> None:
        self.engine.stop()
        self.root.destroy()

    # ---------------- Localization ----------------
    def _retranslate_all(self) -> None:
        t = self.i18n.t
        self.root.title(t("app_title"))
        self.lbl_title.configure(text=t("app_title"))
        self.lbl_subtitle.configure(text=t("subtitle"))

        is_uk = self.i18n.lang == LANG_UK
        self.btn_uk.configure(bg=ACCENT if is_uk else BG_INPUT, fg="#FFFFFF" if is_uk else TEXT_SECONDARY)
        self.btn_en.configure(bg=ACCENT if not is_uk else BG_INPUT, fg="#FFFFFF" if not is_uk else TEXT_SECONDARY)

        self.btn_connect.configure(text=t("btn_connect"))
        self.btn_copy_svc.configure(text=t("btn_copy_service"))
        self.btn_html_report.configure(text=t("btn_html_report"))
        self.btn_install_apk.configure(text=t("btn_install_apk"))
        self.btn_auto.configure(text=t("btn_full_test"))
        self.btn_refresh.configure(text=t("btn_refresh"))

        self.nb.tab(0, text=t("tab_pinmap"))
        self.nb.tab(1, text=t("tab_passport"))
        self.nb.tab(2, text=t("tab_pc_ports"))
        self.nb.tab(3, text=t("tab_speed"))
        self.nb.tab(4, text=t("tab_wiggle"))
        self.nb.tab(5, text=t("tab_history"))

        # Tab 1
        self.usbc_diagram.retranslate()
        self.lbl_pinmap_title.configure(text=t("pinmap_title"))
        self.lbl_pinmap_hint.configure(text=t("pinmap_hint"))
        self.lbl_wiz_title.configure(text=t("wiz_title"))
        self.btn_wiz_skip.configure(text=t("wiz_btn_skip_wiggle"))
        self.btn_wiz_reset.configure(text=t("wiz_btn_reset"))
        self.wiz_hdr_metric.configure(text=t("wiz_col_metric"))
        self.wiz_hdr_a.configure(text=t("wiz_col_a"))
        self.wiz_hdr_b.configure(text=t("wiz_col_b"))
        for rk, (lm, _, _) in self._wiz_rows.items():
            lm.configure(text=t(rk))

        # Tab 2
        self.lbl_sec_pc.configure(text=t("section_pc_port"))
        self.lbl_sec_ph.configure(text=t("section_phone"))
        self.lbl_sec_pwr.configure(text=t("section_power"))
        for k, (lk, _) in self._pc_kv.items():
            lk.configure(text=t(k))
        for k, (lk, _) in self._ph_kv.items():
            lk.configure(text=t(k))
        for k, (lm, _) in self._pwr_tiles.items():
            lm.configure(text=t(k))
        self.power_graph.set_title(t("graph_power_title"), t("graph_waiting"))
        self.lbl_stress_title.configure(text=t("stress_title"))
        self.btn_stress_1m.configure(text=t("stress_start_1m"))
        self.btn_stress_3m.configure(text=t("stress_start_3m"))
        self.btn_stress_5m.configure(text=t("stress_start_5m"))
        self.btn_stress_stop.configure(text=t("stress_stop"))

        # Tab 3
        self.lbl_pc_ports_title.configure(text=t("pc_ports_title"))
        self.lbl_pc_events_title.configure(text=t("pc_events_title"))
        col_keys = {
            "hub": "pc_ports_col_hub",
            "vid": "pc_ports_col_vid",
            "name": "pc_ports_col_name",
            "speed": "pc_ports_col_speed",
            "status": "pc_ports_col_status",
            "ifaces": "pc_ports_col_ifaces",
        }
        for c, ck in col_keys.items():
            self.ports_tree.heading(c, text=t(ck))

        # Tab 4
        self.lbl_speed_desc.configure(text=t("speed_desc"))
        self.lbl_speed_size.configure(text=t("speed_size_lbl"))
        self.btn_speed_start.configure(text=t("speed_start_btn"))
        for k, (lt, _) in self._spd_tiles.items():
            lt.configure(text=t(k))

        # Tab 5
        self.lbl_wig_desc.configure(text=t("wiggle_desc"))
        self.lbl_wig_dur.configure(text=t("wiggle_duration_lbl"))
        self.btn_wig_start.configure(text=t("wiggle_start_btn"))
        self.btn_wig_stop.configure(text=t("wiggle_stop_btn"))
        for rb, sec in self._wig_radios:
            rb.configure(text=f"{sec}s" if sec else t("wiggle_manual"))
        for k, (lt, _) in self._wig_tiles.items():
            lt.configure(text=t(k))
        self.rtt_graph.set_title(t("graph_rtt_title"), t("graph_waiting"))

        self.lbl_footer.configure(text=t("log_info_ready"), fg=TEXT_SECONDARY)
        self.tab_history.retranslate()
        self._render_state(self._last_state)

    # ---------------- State Rendering ----------------
    def _on_engine_state(self, st: EngineState) -> None:
        self._last_state = st
        self.root.after(0, lambda: self._render_state(st))

    def _render_state(self, st: EngineState) -> None:
        t = self.i18n.t

        # Connection pill
        badge_txt = t(st.status_key)
        if st.peer_label and st.transport in (TRANSPORT_WIFI, TRANSPORT_BLUETOOTH):
            badge_txt = f"{badge_txt} ({st.peer_label})"
        if st.transport in (TRANSPORT_USB_ADB, TRANSPORT_WIFI, TRANSPORT_BLUETOOTH):
            self.lbl_conn_badge.configure(text=badge_txt, fg=OK_FG, bg=OK_BG)
        elif st.primary_usb is not None:
            self.lbl_conn_badge.configure(text=badge_txt, fg=WARN_FG, bg=WARN_BG)
        else:
            self.lbl_conn_badge.configure(text=badge_txt, fg=TEXT_SECONDARY, bg=BG_INPUT)

        # Grade badge & sound toggle
        g = st.grade
        gfg, gbg = level_colors(g.level)
        self.lbl_grade_badge.configure(
            text=f"{t('grade_label')}: {g.grade} ({g.score})" if g.grade != "—" else f"{t('grade_label')}: —",
            fg=gfg,
            bg=gbg,
        )
        self.btn_sound.configure(
            text=t("btn_sound_off") if st.sound_muted else t("btn_sound_on"),
            fg=TEXT_MUTED if st.sound_muted else OK_FG,
        )

        # GitHub update banner
        if st.update_info and st.update_info.available:
            self.lbl_update_banner.configure(text=t("update_banner", ver=st.update_info.latest_version))
            if not self.update_banner.winfo_ismapped():
                self.update_banner.pack(fill="x", padx=10, pady=(0, 4), before=self.verdict_outer)
        elif self.update_banner.winfo_ismapped():
            self.update_banner.pack_forget()

        # Verdict Banner
        v = st.verdict
        fg, bg = level_colors(v.level)
        self.verdict_outer.configure(bg=fg if v.level in ("OK", "WARN", "FAIL") else BORDER)
        self.verdict_box.configure(bg=bg)
        self.verdict_top.configure(bg=bg)
        self.lbl_v_badge.configure(text=v.level, fg="#FFFFFF" if v.level != "WARN" else "#000000", bg=fg)

        params = dict(v.params)
        if "link_key" in params:
            params["link"] = t(params.pop("link_key"))
        self.lbl_v_title.configure(text=t(v.title_key, **params), bg=bg, fg=fg)
        self.lbl_v_sum.configure(text=t(v.summary_key, **params), bg=bg, fg=TEXT_PRIMARY)
        self.lbl_v_cause.configure(text=t(v.cause_key, **params), bg=bg, fg=TEXT_SECONDARY)

        # Tab 1: 24-Pin Diagram, Pin Map & Wizard
        if st.pins:
            self.usbc_diagram.update_pins(st.pins)
            self.pin_map.update_pins(st.pins)
        self._render_wizard(st)

        # Tab 2: Passport & Power
        self._render_passport(st)

        # Tab 3: All PC USB Ports & Event Log
        self._render_pc_ports(st)

        # Tab 4: Speed
        self._render_speed(st)

        # Tab 5: Wiggle
        self._render_wiggle(st)

        # Tab 6: Comparator & History
        self.tab_history.render(st)

    def _render_wizard(self, st: EngineState) -> None:
        t = self.i18n.t
        step = st.wizard_step
        if step == "idle":
            self.lbl_wiz_instr.configure(text=t("wiz_idle"), fg=INFO_FG)
            self.btn_wiz_primary.configure(text=t("wiz_btn_start"), state="normal")
            self.btn_wiz_skip.configure(state="disabled")
        elif step == "step_a":
            self.lbl_wiz_instr.configure(text=t("wiz_step_a"), fg=WARN_FG)
            self.btn_wiz_primary.configure(text=t("wiz_btn_capture_a"), state="normal")
            self.btn_wiz_skip.configure(state="disabled")
        elif step == "step_b":
            self.lbl_wiz_instr.configure(text=t("wiz_step_b"), fg=WARN_FG)
            self.btn_wiz_primary.configure(text=t("wiz_btn_capture_b"), state="normal")
            self.btn_wiz_skip.configure(state="disabled")
        elif step == "step_wiggle":
            self.lbl_wiz_instr.configure(text=t("wiz_step_wiggle", sec=st.wizard_wiggle_left), fg=CYAN)
            self.btn_wiz_primary.configure(text=t("wiz_btn_capture_b"), state="disabled")
            self.btn_wiz_skip.configure(state="normal")
        else:
            self.lbl_wiz_instr.configure(text=t("wiz_step_done"), fg=OK_FG)
            self.btn_wiz_primary.configure(text=t("wiz_btn_start"), state="normal")
            self.btn_wiz_skip.configure(state="disabled")

        def _fmt_side(obs: SideObservation | None) -> dict[str, str]:
            if not obs or not obs.captured:
                return {k: "—" for k in self._wiz_rows}
            vbus_s = f"{obs.current_ma} mA / {obs.voltage_mv} mV" if obs.vbus_present else "0 mA (NO VBUS)"
            usb_s = f"Conn={'ON' if obs.usb_connected else 'OFF'} | Cfg={'ON' if obs.usb_configured else 'OFF'}"
            win_s = t(obs.win_status_key) if obs.win_status_key else t("badge_no_link")
            spd_s = t(obs.speed_key) if obs.win_detected else "—"
            err_s = (
                t("pnp_code_43")
                if obs.win_pnp_code == 43
                else (t("pnp_code_other", code=obs.win_pnp_code) if obs.win_pnp_code else (win_s if obs.has_win_error else "OK"))
            )
            return {
                "wiz_m_vbus": vbus_s,
                "wiz_m_usb_state": usb_s,
                "wiz_m_win_status": win_s,
                "wiz_m_speed": spd_s,
                "wiz_m_errors": err_s,
            }

        fa = _fmt_side(st.side_a)
        fb = _fmt_side(st.side_b)
        for rk, (_, la, lb) in self._wiz_rows.items():
            la.configure(text=fa[rk])
            lb.configure(text=fb[rk])
            diff = st.side_a and st.side_b and st.side_a.captured and st.side_b.captured and fa[rk] != fb[rk] and rk != "wiz_m_vbus"
            la.configure(fg=WARN_FG if diff else TEXT_PRIMARY)
            lb.configure(fg=WARN_FG if diff else TEXT_PRIMARY)

    def _render_passport(self, st: EngineState) -> None:
        t = self.i18n.t
        na = t("na")
        u = st.primary_usb
        ucsi_txt = ", ".join(st.scan.usb4_ucsi_controllers) if st.scan.usb4_ucsi_controllers else t("no")

        if u:
            vendor_model = f"{u.vendor_name + ' · ' if u.vendor_name else ''}{u.product_name}"
            st_txt = t(u.connection_status_key) if u.connection_status_key else na
            if u.pnp_problem_code == 43:
                st_txt = t("pnp_code_43")
            elif u.pnp_problem_code:
                st_txt = t("pnp_code_other", code=u.pnp_problem_code)
            pc_vals = {
                "lbl_vendor_model": vendor_model,
                "lbl_vid_pid": f"{u.vid} : {u.pid}" + (f"  (USB {u.bcd_usb})" if u.bcd_usb else ""),
                "lbl_pc_port": f"{u.hub_label} · {t('port_num', port=u.port_index)}" if u.port_index else u.hub_label,
                "lbl_link_speed": t(u.speed_key),
                "lbl_port_status": st_txt,
                "lbl_ucsi_host": ucsi_txt,
                "lbl_max_power": f"{u.max_power_ma} mA" if u.max_power_ma else na,
                "lbl_interfaces": ", ".join(u.interfaces) if u.interfaces else na,
                "lbl_disconnects": str(st.disconnect_count),
            }
        else:
            pc_vals = {
                "lbl_vendor_model": na,
                "lbl_vid_pid": na,
                "lbl_pc_port": na,
                "lbl_link_speed": t("badge_no_link"),
                "lbl_port_status": t("badge_no_link"),
                "lbl_ucsi_host": ucsi_txt,
                "lbl_max_power": na,
                "lbl_interfaces": na,
                "lbl_disconnects": str(st.disconnect_count),
            }

        for k, val in pc_vals.items():
            lv = self._pc_kv[k][1]
            fg = FAIL_FG if (k == "lbl_port_status" and u and u.is_error) else TEXT_PRIMARY
            lv.configure(text=val, fg=fg)

        tel = st.telemetry or {}
        h = st.hello_info or {}
        ds = st.dumpsys

        usb_state_txt = (
            f"Connected: {t('yes') if tel.get('usbConnected') else t('no')}  |  "
            f"Configured: {t('yes') if tel.get('usbConfigured') else t('no')}"
            if tel
            else na
        )
        prof_key = f"profile_{tel.get('chargeProfile', 'none')}" if tel else ""
        chg_txt = t(prof_key) if prof_key in ("profile_none", "profile_slow", "profile_usb", "profile_fast", "profile_superfast") else na
        if ds and ds.charge_type:
            chg_txt = f"{t('charge_' + ds.charge_type)} · {chg_txt}" if chg_txt != na else t("charge_" + ds.charge_type)

        moist_txt = na
        moist_fg = TEXT_PRIMARY
        if ds and (ds.contaminant_detected or ds.raw_contaminant):
            moist_txt = t("moisture_detected") if ds.contaminant_detected else t("moisture_clean")
            moist_fg = FAIL_FG if ds.contaminant_detected else OK_FG

        proto_key = str(tel.get("chargingProtocol") or "protocol_none") if tel else ""
        proto_txt = t(proto_key) if proto_key in ("protocol_none", "protocol_usb_5v", "protocol_qc_afc_9v", "protocol_pd_pps", "protocol_sfc_25w") else na
        sag_mv = max(int(tel.get("voltageSagMv", 0)), st.stress_voltage_sag_mv) if tel else st.stress_voltage_sag_mv
        sag_txt = f"{sag_mv} mV" if (tel or st.stress_voltage_sag_mv) else na
        trend_v = float(tel.get("tempDeltaPerMin", 0.0)) if tel else 0.0
        trend_txt = f"{trend_v:+.2f} °C/min" if tel else na

        ph_vals = {
            "lbl_transport": f"{st.transport}" + (f" ({st.peer_label})" if st.peer_label else ""),
            "lbl_android_ver": (
                f"{h.get('manufacturer', '')} {h.get('model', '')} · Android {h.get('androidVersion', '')}".strip()
                if h
                else na
            ),
            "lbl_usb_state": usb_state_txt,
            "lbl_usb_flaps": str(tel.get("usbFlapCount", 0)) if tel else na,
            "lbl_charge_type": chg_txt,
            "lbl_charge_protocol": proto_txt,
            "lbl_voltage_sag": sag_txt,
            "lbl_temp_trend": trend_txt,
            "lbl_usb_funcs": tel.get("usbFunctions") or (ds.usb_functions if ds and ds.usb_functions else na),
            "lbl_moisture": moist_txt,
            "lbl_otg_support": (t("yes") if h.get("otgSupported") else t("no")) if h else na,
        }
        for k, val in ph_vals.items():
            lv = self._ph_kv[k][1]
            fg = moist_fg if k == "lbl_moisture" else (WARN_FG if k == "lbl_voltage_sag" and sag_mv >= 250 else TEXT_PRIMARY)
            lv.configure(text=val, fg=fg)

        # Stress test status bar
        self.btn_stress_stop.configure(state="normal" if st.stress_active else "disabled")
        for b in (self.btn_stress_1m, self.btn_stress_3m, self.btn_stress_5m):
            b.configure(state="disabled" if st.stress_active else "normal")
        if st.stress_active:
            self.lbl_stress_status.configure(
                text=t(
                    "stress_running",
                    elapsed=int(st.stress_elapsed_s),
                    dur=st.stress_duration_s,
                    dt=st.stress_temp_delta,
                    pw=st.stress_peak_w,
                    sag=st.stress_voltage_sag_mv,
                ),
                fg=CYAN,
            )
        elif st.stress_finished:
            self.lbl_stress_status.configure(
                text=t(
                    "stress_done",
                    dt=st.stress_temp_delta,
                    aw=st.stress_avg_w,
                    pw=st.stress_peak_w,
                    sag=st.stress_voltage_sag_mv,
                ),
                fg=OK_FG,
            )
        else:
            self.lbl_stress_status.configure(text="")

        # Power tiles
        if tel:
            cur = int(tel.get("currentMa", 0))
            mv = int(tel.get("voltageMv", 0))
            watts = float(tel.get("powerWatts", 0.0))
            temp = float(tel.get("temperatureC", 0.0))
            bat = int(tel.get("batteryLevel", 0))
            stab = int(tel.get("stabilityScore", 100))
            self._pwr_tiles["lbl_current"][1].configure(text=f"{cur} mA", fg=OK_FG if cur >= 300 else WARN_FG)
            self._pwr_tiles["lbl_voltage"][1].configure(text=f"{mv} mV", fg=CYAN)
            self._pwr_tiles["lbl_power"][1].configure(text=f"{watts:.2f} W", fg=TEXT_PRIMARY)
            self._pwr_tiles["lbl_temp"][1].configure(text=f"{temp:.1f} °C", fg=WARN_FG if temp >= 42 else TEXT_PRIMARY)
            self._pwr_tiles["lbl_battery"][1].configure(text=f"{bat}%", fg=TEXT_PRIMARY)
            self._pwr_tiles["lbl_stability"][1].configure(text=f"{stab}%", fg=OK_FG if stab >= 80 else WARN_FG)
        else:
            for mk in self._pwr_tiles:
                self._pwr_tiles[mk][1].configure(text=na, fg=TEXT_MUTED)

        if st.power_history:
            self.power_graph.set_data([float(x[1]) for x in st.power_history])

    def _render_pc_ports(self, st: EngineState) -> None:
        t = self.i18n.t
        self.ports_tree.delete(*self.ports_tree.get_children())
        for d in st.scan.all_devices:
            hub_str = f"{d.hub_label} #{d.port_index}" if d.port_index else d.hub_label
            st_str = t(d.connection_status_key) if d.connection_status_key else t("conn_ok")
            if d.pnp_problem_code == 43:
                st_str = t("pnp_code_43")
            elif d.pnp_problem_code:
                st_str = t("pnp_code_other", code=d.pnp_problem_code)
            tags = ("err",) if d.is_error else (("phone",) if d.is_phone_candidate else ())
            self.ports_tree.insert(
                "",
                "end",
                values=(
                    hub_str,
                    f"{d.vid}:{d.pid}",
                    d.product_name,
                    t(d.speed_key),
                    st_str,
                    ", ".join(d.interfaces) if d.interfaces else "—",
                ),
                tags=tags,
            )

        self.events_list.delete(0, "end")
        if not st.events:
            self.events_list.insert("end", t("pc_events_empty"))
        else:
            is_uk = self.i18n.lang == LANG_UK
            for ev in st.events[:40]:
                msg = ev.msg_uk if is_uk else ev.msg_en
                self.events_list.insert("end", f"[{ev.ts_str}] [{ev.level}] {msg}")

    def _render_speed(self, st: EngineState) -> None:
        t = self.i18n.t
        self.speed_prog["value"] = int(st.speed_progress * 100)
        self.lbl_speed_phase.configure(text=st.speed_phase or st.last_message)
        self.btn_speed_start.configure(state="disabled" if st.speed_running else "normal")

        w = st.speed_write
        r = st.speed_read
        self._spd_tiles["speed_write_lbl"][1].configure(text=f"{w.mbps:.1f} MB/s" if w else "—", fg=OK_FG if w else TEXT_PRIMARY)
        self._spd_tiles["speed_read_lbl"][1].configure(text=f"{r.mbps:.1f} MB/s" if r else "—", fg=CYAN if r else TEXT_PRIMARY)

        if w or r:
            sha_ok = (w.integrity_ok if w else True) and (r.integrity_ok if r else True)
            crc_ok = (w.crc_ok if w else True) and (r.crc_ok if r else True)
            self._spd_tiles["speed_sha_lbl"][1].configure(text=t("speed_ok") if sha_ok else t("speed_fail"), fg=OK_FG if sha_ok else FAIL_FG)
            self._spd_tiles["speed_crc_lbl"][1].configure(text=t("speed_ok") if crc_ok else t("speed_fail"), fg=OK_FG if crc_ok else FAIL_FG)
        else:
            self._spd_tiles["speed_sha_lbl"][1].configure(text="—", fg=TEXT_PRIMARY)
            self._spd_tiles["speed_crc_lbl"][1].configure(text="—", fg=TEXT_PRIMARY)

        is_ss = st.primary_usb is not None and st.primary_usb.speed_code >= 3
        self._spd_tiles["speed_norm_lbl"][1].configure(text=t("speed_norm_usb3") if is_ss else t("speed_norm_usb2"), fg=TEXT_SECONDARY)

    def _render_wiggle(self, st: EngineState) -> None:
        t = self.i18n.t
        w = st.wiggle
        self.btn_wig_start.configure(state="disabled" if w.active else "normal")
        self.btn_wig_stop.configure(state="normal" if w.active else "disabled")

        if w.active:
            self.lbl_wig_status.configure(text=t("wiggle_running", elapsed=int(w.elapsed_s), tr=w.transport), fg=CYAN)
        elif w.finished:
            self.lbl_wig_status.configure(text=t("wiggle_done"), fg=OK_FG)
        else:
            self.lbl_wig_status.configure(text="", fg=TEXT_SECONDARY)

        self._wig_tiles["wiggle_packets"][1].configure(text=f"{w.received} / {w.sent}")
        self._wig_tiles["wiggle_rtt"][1].configure(text=f"{w.avg_rtt_ms:.1f} / {w.max_rtt_ms:.1f} ms" if w.received else "—")
        self._wig_tiles["wiggle_flaps"][1].configure(text=str(w.usb_flaps), fg=FAIL_FG if w.usb_flaps >= 2 else (WARN_FG if w.usb_flaps else OK_FG))
        self._wig_tiles["wiggle_freezes"][1].configure(text=str(w.freezes), fg=WARN_FG if w.freezes >= 2 else TEXT_PRIMARY)
        self._wig_tiles["wiggle_disc"][1].configure(text=str(w.disconnects), fg=FAIL_FG if w.disconnects > 0 else OK_FG)
        self._wig_tiles["wiggle_dips"][1].configure(text=str(w.current_dips), fg=WARN_FG if w.current_dips > 0 else OK_FG)

        if st.rtt_history:
            self.rtt_graph.set_data([float(x[1]) for x in st.rtt_history])
