"""Interactive vector 24-pin USB-C receptacle diagram with live hover tooltips (UA/EN)."""

from __future__ import annotations

import tkinter as tk

from ..html_report import USBC_BOT_ROW, USBC_TOP_ROW
from ..i18n import I18N
from ..line_diagnostics import PinLineStatus, format_pin_detail
from .theme import (
    BG_CARD,
    BG_DARK,
    BG_INPUT,
    BORDER,
    FONT_BODY_BOLD,
    FONT_SMALL,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    level_colors,
)

_PIN_DESC_KEY = {
    "GND": "usbc_pin_gnd",
    "VBUS": "usbc_pin_vbus",
    "CC1": "usbc_pin_cc1",
    "CC2": "usbc_pin_cc2",
    "D+": "usbc_pin_dp",
    "D-": "usbc_pin_dm",
    "TX1+": "usbc_pin_tx1",
    "TX1-": "usbc_pin_tx1",
    "RX1+": "usbc_pin_rx1",
    "RX1-": "usbc_pin_rx1",
    "TX2+": "usbc_pin_tx2",
    "TX2-": "usbc_pin_tx2",
    "RX2+": "usbc_pin_rx2",
    "RX2-": "usbc_pin_rx2",
    "SBU1": "usbc_pin_sbu",
    "SBU2": "usbc_pin_sbu",
}

_STATUS_KEY = {
    "OK": "pin_st_ok",
    "WARN": "pin_st_warn",
    "FAIL": "pin_st_fail",
    "UNTESTED": "pin_st_untested",
    "SBU": "pin_st_untested",
}


class UsbCDiagramWidget(tk.Frame):
    def __init__(self, parent: tk.Misc, i18n: I18N) -> None:
        super().__init__(parent, bg=BG_CARD, padx=10, pady=8, highlightbackground=BORDER, highlightthickness=1)
        self.i18n = i18n
        self._pins_map: dict[str, PinLineStatus] = {}
        self._tooltip_win: tk.Toplevel | None = None

        hdr = tk.Frame(self, bg=BG_CARD)
        hdr.pack(fill="x")
        self.lbl_title = tk.Label(hdr, text="", bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_BODY_BOLD, anchor="w")
        self.lbl_title.pack(side="left")
        self.lbl_hint = tk.Label(hdr, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=("Segoe UI", 8), anchor="e")
        self.lbl_hint.pack(side="right")

        self.canvas = tk.Canvas(self, height=116, bg=BG_CARD, highlightthickness=0, cursor="hand2")
        self.canvas.pack(fill="x", pady=(4, 0))
        self.canvas.bind("<Configure>", lambda _e: self._redraw())

    def retranslate(self) -> None:
        self.lbl_title.configure(text=self.i18n.t("usbc_diag_title"))
        self.lbl_hint.configure(text=self.i18n.t("usbc_diag_hint"))
        self._redraw()

    def update_pins(self, pins: list[PinLineStatus]) -> None:
        self._pins_map = {p.pin_id: p for p in pins}
        self._redraw()

    def _pin_colors(self, grp: str) -> tuple[str, str, str]:
        if grp == "sbu":
            return "#64748B", "#263348", "SBU"
        pin = self._pins_map.get(grp)
        level = pin.level if pin else "UNTESTED"
        fg, bg = level_colors(level)
        if level == "UNTESTED":
            return "#64748B", "#1E293B", level
        return fg, bg, level

    def _redraw(self) -> None:
        c = self.canvas
        c.delete("all")
        w = max(560, c.winfo_width())
        h = max(108, c.winfo_height())

        pad_x = 18
        shell_w = w - pad_x * 2
        shell_h = 98
        y_top = (h - shell_h) / 2

        # Outer metallic USB-C shell (pill shape)
        r = shell_h / 2
        self._draw_pill(c, pad_x, y_top, pad_x + shell_w, y_top + shell_h, r, fill=BG_INPUT, outline="#475569", width=3)
        # Inner cavity
        self._draw_pill(
            c, pad_x + 12, y_top + 10, pad_x + shell_w - 12, y_top + shell_h - 10, r - 10,
            fill="#141E30", outline="#334155", width=1
        )
        # Center tongue
        tongue_y = y_top + shell_h / 2 - 4
        c.create_rectangle(pad_x + 36, tongue_y, pad_x + shell_w - 36, tongue_y + 8, fill="#0B1220", outline="#334155")

        avail_w = shell_w - 84
        step = avail_w / 12.0
        box_w = min(54.0, step - 6.0)
        box_h = 28.0
        x_start = pad_x + 42 + (step - box_w) / 2

        for row_idx, row_pins in enumerate((USBC_TOP_ROW, USBC_BOT_ROW)):
            by = y_top + 16 if row_idx == 0 else y_top + shell_h - 16 - box_h
            for i, (pid, label, grp) in enumerate(row_pins):
                bx = x_start + i * step
                fg, bg, lvl = self._pin_colors(grp)
                tag = f"pin_{pid}"
                c.create_rectangle(bx, by, bx + box_w, by + box_h, fill=bg, outline=fg, width=2, tags=(tag,))
                c.create_text(
                    bx + box_w / 2, by + 9, text=pid, fill=TEXT_PRIMARY,
                    font=("Consolas", 8, "bold"), tags=(tag,)
                )
                c.create_text(
                    bx + box_w / 2, by + 20, text=label, fill=fg,
                    font=("Segoe UI", 7, "bold"), tags=(tag,)
                )
                c.tag_bind(tag, "<Enter>", lambda e, p=pid, lb=label, g=grp, lv=lvl: self._show_tip(e, p, lb, g, lv))
                c.tag_bind(tag, "<Motion>", self._move_tip)
                c.tag_bind(tag, "<Leave>", lambda _e: self._hide_tip())

    @staticmethod
    def _draw_pill(c: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, **kw) -> None:
        r = min(r, (y2 - y1) / 2, (x2 - x1) / 2)
        pts = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        c.create_polygon(pts, smooth=True, splinesteps=24, **kw)

    def _show_tip(self, event: tk.Event, pid: str, label: str, grp: str, level: str) -> None:
        self._hide_tip()
        t = self.i18n.t
        desc = t(_PIN_DESC_KEY.get(label, "usbc_pin_sbu"))
        st_lbl = t(_STATUS_KEY.get(level, "pin_st_untested"))
        detail = ""
        if grp != "sbu" and grp in self._pins_map:
            detail = "\n" + format_pin_detail(self.i18n, self._pins_map[grp])
        text = f"{pid} · {label}\n{desc}\n{t('usbc_tip_status', status=st_lbl)}{detail}"

        tw = tk.Toplevel(self)
        tw.wm_overrideredirect(True)
        tw.configure(bg=BORDER, padx=1, pady=1)
        fg, _ = level_colors(level if grp != "sbu" else "INFO")
        tk.Label(
            tw, text=text, justify="left", bg=BG_DARK, fg=TEXT_PRIMARY,
            font=FONT_SMALL, padx=10, pady=7, wraplength=320,
            highlightbackground=fg, highlightthickness=1,
        ).pack()
        tw.wm_geometry(f"+{event.x_root + 14}+{event.y_root + 14}")
        self._tooltip_win = tw

    def _move_tip(self, event: tk.Event) -> None:
        if self._tooltip_win is not None:
            try:
                self._tooltip_win.wm_geometry(f"+{event.x_root + 14}+{event.y_root + 14}")
            except tk.TclError:
                pass

    def _hide_tip(self) -> None:
        if self._tooltip_win is not None:
            try:
                self._tooltip_win.destroy()
            except tk.TclError:
                pass
            self._tooltip_win = None
