"""Modal Connect Dialog: Crisp QR Code (Reverse-Connect), Wi-Fi LAN Scan + Direct IP, and Bluetooth Classic."""

from __future__ import annotations

import threading
import tkinter as tk
from tkinter import ttk

from ..bt_discovery import BtDeviceInfo
from ..config import TCP_PORT
from ..i18n import I18N
from ..test_engine import DiagnosticEngine
from ..wifi_discovery import WifiPhoneInfo
from .theme import (
    ACCENT,
    BG_CARD,
    BG_DARK,
    BG_INPUT,
    BORDER,
    FAIL_FG,
    FONT_BODY,
    FONT_BODY_BOLD,
    FONT_H2,
    FONT_MONO,
    FONT_SMALL,
    OK_FG,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
)


class ConnectDialog(tk.Toplevel):
    def __init__(self, parent: tk.Misc, engine: DiagnosticEngine, i18n: I18N) -> None:
        super().__init__(parent)
        self.engine = engine
        self.i18n = i18n
        self._wifi_phones: list[WifiPhoneInfo] = []
        self._bt_devices: list[BtDeviceInfo] = []

        self.title(i18n.t("dlg_conn_title"))
        self.configure(bg=BG_DARK)
        self.geometry("760x560")
        self.minsize(700, 520)
        self.transient(parent)
        self.grab_set()

        self._build_ui()
        self._render_qr()
        self._scan_wifi_async()
        self._scan_bt_async()

    def _build_ui(self) -> None:
        main = tk.Frame(self, bg=BG_DARK, padx=14, pady=12)
        main.pack(fill="both", expand=True)

        # Top split: Left = QR Code, Right = Wi-Fi & Bluetooth
        cols = tk.Frame(main, bg=BG_DARK)
        cols.pack(fill="both", expand=True)
        cols.grid_columnconfigure(0, weight=5)
        cols.grid_columnconfigure(1, weight=6)
        cols.grid_rowconfigure(0, weight=1)

        # --- Left Column: QR Code ---
        qr_card = tk.Frame(cols, bg=BG_CARD, padx=14, pady=12, highlightbackground=BORDER, highlightthickness=1)
        qr_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        tk.Label(qr_card, text=self.i18n.t("dlg_qr_sec"), bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_H2).pack(anchor="w")
        tk.Label(
            qr_card,
            text=self.i18n.t("dlg_qr_hint"),
            bg=BG_CARD,
            fg=TEXT_SECONDARY,
            font=FONT_SMALL,
            justify="left",
            wraplength=290,
        ).pack(anchor="w", pady=(4, 10))

        self.qr_canvas = tk.Canvas(qr_card, width=250, height=250, bg="#FFFFFF", highlightthickness=0)
        self.qr_canvas.pack(pady=6)

        self.lbl_qr_listen = tk.Label(qr_card, text="", bg=BG_CARD, fg=OK_FG, font=FONT_MONO, wraplength=290)
        self.lbl_qr_listen.pack(anchor="w", pady=(8, 2))

        self.lbl_qr_uri = tk.Label(qr_card, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=("Consolas", 8), wraplength=290, justify="left")
        self.lbl_qr_uri.pack(anchor="w")

        # --- Right Column: Wi-Fi & Bluetooth ---
        right = tk.Frame(cols, bg=BG_DARK)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        # Wi-Fi Card
        wifi_card = tk.Frame(right, bg=BG_CARD, padx=12, pady=10, highlightbackground=BORDER, highlightthickness=1)
        wifi_card.pack(fill="both", expand=True, pady=(0, 8))

        hdr_w = tk.Frame(wifi_card, bg=BG_CARD)
        hdr_w.pack(fill="x")
        tk.Label(hdr_w, text=self.i18n.t("dlg_wifi_sec"), bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_H2).pack(side="left")
        ttk.Button(hdr_w, text=self.i18n.t("dlg_btn_scan_wifi"), style="Secondary.TButton", command=self._scan_wifi_async).pack(side="right")

        self.wifi_list = tk.Listbox(
            wifi_card,
            height=4,
            bg=BG_INPUT,
            fg=TEXT_PRIMARY,
            selectbackground=ACCENT,
            highlightthickness=1,
            highlightbackground=BORDER,
            font=FONT_SMALL,
        )
        self.wifi_list.pack(fill="both", expand=True, pady=(6, 6))
        self.wifi_list.bind("<<ListboxSelect>>", self._on_wifi_select)

        man_row = tk.Frame(wifi_card, bg=BG_CARD)
        man_row.pack(fill="x")
        tk.Label(man_row, text=self.i18n.t("dlg_wifi_manual"), bg=BG_CARD, fg=TEXT_SECONDARY, font=FONT_SMALL).pack(side="left")
        self.ip_var = tk.StringVar()
        self.ip_entry = tk.Entry(
            man_row,
            textvariable=self.ip_var,
            bg=BG_INPUT,
            fg=TEXT_PRIMARY,
            insertbackground=TEXT_PRIMARY,
            relief="flat",
            font=FONT_MONO,
            width=18,
        )
        self.ip_entry.pack(side="left", padx=6, ipady=4)
        ttk.Button(man_row, text=self.i18n.t("dlg_btn_connect_ip"), style="Accent.TButton", command=self._connect_wifi).pack(side="right")

        # Bluetooth Card
        bt_card = tk.Frame(right, bg=BG_CARD, padx=12, pady=10, highlightbackground=BORDER, highlightthickness=1)
        bt_card.pack(fill="both", expand=True)

        hdr_b = tk.Frame(bt_card, bg=BG_CARD)
        hdr_b.pack(fill="x")
        tk.Label(hdr_b, text=self.i18n.t("dlg_bt_sec"), bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_H2).pack(side="left")
        ttk.Button(hdr_b, text=self.i18n.t("dlg_btn_scan_bt"), style="Secondary.TButton", command=self._scan_bt_async).pack(side="right")

        tk.Label(
            bt_card,
            text=self.i18n.t("dlg_bt_hint"),
            bg=BG_CARD,
            fg=TEXT_SECONDARY,
            font=("Segoe UI", 8),
            wraplength=360,
            justify="left",
        ).pack(anchor="w", pady=(4, 4))

        self.bt_list = tk.Listbox(
            bt_card,
            height=4,
            bg=BG_INPUT,
            fg=TEXT_PRIMARY,
            selectbackground=ACCENT,
            highlightthickness=1,
            highlightbackground=BORDER,
            font=FONT_SMALL,
        )
        self.bt_list.pack(fill="both", expand=True, pady=(0, 6))

        bt_row = tk.Frame(bt_card, bg=BG_CARD)
        bt_row.pack(fill="x")
        ttk.Button(bt_row, text=self.i18n.t("dlg_btn_connect_bt"), style="Accent.TButton", command=self._connect_bt).pack(side="right")

        # Footer status & actions
        footer = tk.Frame(main, bg=BG_DARK, pady=8)
        footer.pack(fill="x")

        self.lbl_status = tk.Label(footer, text="", bg=BG_DARK, fg=TEXT_SECONDARY, font=FONT_BODY_BOLD)
        self.lbl_status.pack(side="left")

        ttk.Button(footer, text=self.i18n.t("dlg_btn_close"), style="Secondary.TButton", command=self.destroy).pack(side="right", padx=(6, 0))
        ttk.Button(footer, text=self.i18n.t("dlg_btn_disconnect"), style="Secondary.TButton", command=self._disconnect).pack(side="right")

    def _render_qr(self) -> None:
        uri, matrix, ip, port = self.engine.get_qr_info()
        self.lbl_qr_listen.configure(text=self.i18n.t("dlg_qr_listening", ip=ip, port=port))
        self.lbl_qr_uri.configure(text=uri)

        self.qr_canvas.delete("all")
        if not matrix:
            self.qr_canvas.create_text(125, 125, text="qrcode module missing", fill="#000000")
            return

        size = len(matrix)
        canvas_px = 250
        cell = canvas_px / float(size)
        for r, row in enumerate(matrix):
            y0 = r * cell
            y1 = (r + 1) * cell
            for c, dark in enumerate(row):
                if dark:
                    x0 = c * cell
                    x1 = (c + 1) * cell
                    self.qr_canvas.create_rectangle(x0, y0, x1, y1, fill="#000000", outline="")

    def _scan_wifi_async(self) -> None:
        self.wifi_list.delete(0, "end")
        self.wifi_list.insert("end", "Scanning Wi-Fi...")

        def _job():
            phones = self.engine.scan_wifi(1.5)
            def _update():
                if not self.winfo_exists():
                    return
                self._wifi_phones = phones
                self.wifi_list.delete(0, "end")
                if not phones:
                    self.wifi_list.insert("end", self.i18n.t("dlg_no_wifi_found"))
                else:
                    for p in phones:
                        self.wifi_list.insert("end", f"{p.name} ({p.ip}:{p.port}) · Android {p.android}")
                    self.ip_var.set(phones[0].ip)
            self.after(0, _update)
        threading.Thread(target=_job, daemon=True).start()

    def _scan_bt_async(self) -> None:
        self.bt_list.delete(0, "end")
        self.bt_list.insert("end", "Loading Bluetooth...")

        def _job():
            devs = self.engine.scan_bt()
            def _update():
                if not self.winfo_exists():
                    return
                self._bt_devices = devs
                self.bt_list.delete(0, "end")
                if not devs:
                    self.bt_list.insert("end", self.i18n.t("dlg_no_bt_found"))
                else:
                    for d in devs:
                        tag = " [Connected]" if d.connected else ""
                        self.bt_list.insert("end", f"{d.name} ({d.mac}){tag}")
            self.after(0, _update)
        threading.Thread(target=_job, daemon=True).start()

    def _on_wifi_select(self, _event=None) -> None:
        sel = self.wifi_list.curselection()
        if sel and sel[0] < len(self._wifi_phones):
            self.ip_var.set(self._wifi_phones[sel[0]].ip)

    def _connect_wifi(self) -> None:
        ip = self.ip_var.get().strip()
        if not ip:
            return
        self.lbl_status.configure(text=self.i18n.t("dlg_connecting"), fg=TEXT_SECONDARY)

        def _job():
            ok, msg = self.engine.connect_wifi(ip, TCP_PORT)
            def _done():
                if not self.winfo_exists():
                    return
                if ok:
                    self.lbl_status.configure(text=f"OK ({ip})", fg=OK_FG)
                    self.after(350, self.destroy)
                else:
                    self.lbl_status.configure(text=f"Error: {msg}", fg=FAIL_FG)
            self.after(0, _done)
        threading.Thread(target=_job, daemon=True).start()

    def _connect_bt(self) -> None:
        sel = self.bt_list.curselection()
        if not sel or sel[0] >= len(self._bt_devices):
            return
        dev = self._bt_devices[sel[0]]
        self.lbl_status.configure(text=self.i18n.t("dlg_connecting"), fg=TEXT_SECONDARY)

        def _job():
            ok, msg = self.engine.connect_bt(dev.mac)
            def _done():
                if not self.winfo_exists():
                    return
                if ok:
                    self.lbl_status.configure(text=f"OK ({dev.name})", fg=OK_FG)
                    self.after(350, self.destroy)
                else:
                    self.lbl_status.configure(text=f"Error: {msg}", fg=FAIL_FG)
            self.after(0, _done)
        threading.Thread(target=_job, daemon=True).start()

    def _disconnect(self) -> None:
        self.engine.disconnect_wireless()
        self.lbl_status.configure(text="Disconnected", fg=TEXT_SECONDARY)
