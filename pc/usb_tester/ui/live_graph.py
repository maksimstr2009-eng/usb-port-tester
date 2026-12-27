"""Lightweight Canvas real-time line chart for Power (mA/mV) and Wiggle RTT (ms)."""

from __future__ import annotations

import tkinter as tk

from .theme import BG_CARD, BG_INPUT, BORDER, CYAN, FONT_SMALL, OK_FG, TEXT_MUTED, TEXT_SECONDARY


class LiveGraph(tk.Canvas):
    def __init__(
        self,
        parent: tk.Misc,
        title: str = "",
        unit: str = "mA",
        line_color: str = OK_FG,
        secondary_color: str = CYAN,
        height: int = 135,
    ) -> None:
        super().__init__(
            parent,
            height=height,
            bg=BG_INPUT,
            highlightthickness=1,
            highlightbackground=BORDER,
        )
        self.title = title
        self.unit = unit
        self.line_color = line_color
        self.secondary_color = secondary_color
        self._series1: list[float] = []
        self._series2: list[float] = []
        self._waiting_text = "..."
        self.bind("<Configure>", lambda _e: self._redraw())

    def set_title(self, title: str, waiting_text: str = "...") -> None:
        self.title = title
        self._waiting_text = waiting_text
        self._redraw()

    def set_data(self, primary: list[float], secondary: list[float] | None = None) -> None:
        self._series1 = list(primary)
        self._series2 = list(secondary) if secondary else []
        self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        w = max(120, self.winfo_width())
        h = max(80, self.winfo_height())

        # Header title
        self.create_text(10, 10, anchor="nw", text=self.title, fill=TEXT_SECONDARY, font=FONT_SMALL)

        pad_l, pad_r, pad_t, pad_b = 46, 12, 28, 16
        gw = max(20, w - pad_l - pad_r)
        gh = max(20, h - pad_t - pad_b)

        # Grid lines
        for i in range(4):
            y = pad_t + gh * (i / 3.0)
            self.create_line(pad_l, y, w - pad_r, y, fill="#1E293B", dash=(2, 3))

        if len(self._series1) < 2:
            self.create_text(
                w / 2,
                pad_t + gh / 2,
                text=self._waiting_text,
                fill=TEXT_MUTED,
                font=FONT_SMALL,
            )
            return

        lo = min(0.0, min(self._series1))
        hi = max(10.0, max(self._series1) * 1.15)
        span = max(1.0, hi - lo)

        # Y-axis labels
        self.create_text(pad_l - 6, pad_t, anchor="ne", text=f"{int(hi)}", fill=TEXT_MUTED, font=("Consolas", 8))
        self.create_text(pad_l - 6, pad_t + gh, anchor="se", text=f"{int(lo)}", fill=TEXT_MUTED, font=("Consolas", 8))

        pts: list[float] = []
        n = len(self._series1)
        for i, val in enumerate(self._series1):
            x = pad_l + (i / max(1, n - 1)) * gw
            y = pad_t + gh - ((val - lo) / span) * gh
            pts.extend((x, y))
        self.create_line(*pts, fill=self.line_color, width=2, smooth=False)

        # Latest value badge
        latest = self._series1[-1]
        self.create_text(
            w - pad_r,
            10,
            anchor="ne",
            text=f"{latest:.1f} {self.unit}" if isinstance(latest, float) and latest < 100 else f"{int(latest)} {self.unit}",
            fill=self.line_color,
            font=("Consolas", 9, "bold"),
        )
