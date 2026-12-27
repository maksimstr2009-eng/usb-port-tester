"""Visual 6-card USB-C Functional Line Map widget (VBUS/GND, CC1, CC2, D+/D-, TX1/RX1, TX2/RX2)."""

from __future__ import annotations

import tkinter as tk

from ..i18n import I18N
from ..line_diagnostics import PinLineStatus, format_pin_detail
from .theme import (
    BG_CARD,
    BG_DARK,
    BORDER,
    FONT_BODY_BOLD,
    FONT_H2,
    FONT_SMALL,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    level_colors,
)

PIN_STATUS_KEYS = {
    "OK": "pin_st_ok",
    "WARN": "pin_st_warn",
    "FAIL": "pin_st_fail",
    "UNTESTED": "pin_st_untested",
}


class PinMapWidget(tk.Frame):
    """3x2 color-coded card grid representing the 6 functional USB-C line groups."""

    def __init__(self, parent: tk.Misc, i18n: I18N) -> None:
        super().__init__(parent, bg=BG_DARK)
        self.i18n = i18n
        self._cards: dict[str, dict[str, tk.Widget]] = {}

        for col in range(3):
            self.grid_columnconfigure(col, weight=1, uniform="pincol")

        pin_ids = ("vbus", "cc1", "cc2", "data", "tx1", "tx2")
        for idx, pid in enumerate(pin_ids):
            r, c = divmod(idx, 3)
            outer = tk.Frame(self, bg=BORDER, padx=1, pady=1)
            outer.grid(row=r, column=c, sticky="nsew", padx=5, pady=5)

            card = tk.Frame(outer, bg=BG_CARD, padx=12, pady=10)
            card.pack(fill="both", expand=True)

            top = tk.Frame(card, bg=BG_CARD)
            top.pack(fill="x")

            lbl_name = tk.Label(top, text=pid.upper(), bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_H2, anchor="w")
            lbl_name.pack(side="left")

            badge = tk.Label(
                top,
                text="...",
                font=("Segoe UI", 8, "bold"),
                padx=8,
                pady=2,
            )
            badge.pack(side="right")

            lbl_role = tk.Label(card, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=FONT_SMALL, anchor="w")
            lbl_role.pack(fill="x", pady=(2, 6))

            lbl_detail = tk.Label(
                card,
                text="",
                bg=BG_CARD,
                fg=TEXT_PRIMARY,
                font=FONT_SMALL,
                anchor="nw",
                justify="left",
                wraplength=275,
                height=3,
            )
            lbl_detail.pack(fill="both", expand=True)

            self._cards[pid] = {
                "outer": outer,
                "name": lbl_name,
                "badge": badge,
                "role": lbl_role,
                "detail": lbl_detail,
            }

    def update_pins(self, pins: list[PinLineStatus]) -> None:
        for pin in pins:
            w = self._cards.get(pin.pin_id)
            if not w:
                continue
            fg, bg = level_colors(pin.level)
            border_color = fg if pin.level in ("OK", "WARN", "FAIL") else BORDER
            w["outer"].configure(bg=border_color)
            w["name"].configure(text=self.i18n.t(pin.name_key))
            w["role"].configure(text=self.i18n.t(pin.role_key))
            st_key = PIN_STATUS_KEYS.get(pin.level, "pin_st_untested")
            w["badge"].configure(text=self.i18n.t(st_key), fg=fg, bg=bg)
            w["detail"].configure(text=format_pin_detail(self.i18n, pin))
