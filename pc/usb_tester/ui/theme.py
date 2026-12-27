"""Modern dark slate theme palette and ttk styling for USB Port & Cable Tester v2.0."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk

BG_DARK = "#0F172A"
BG_CARD = "#1E293B"
BG_CARD_ALT = "#162033"
BG_INPUT = "#0B1220"
BORDER = "#334155"

TEXT_PRIMARY = "#F1F5F9"
TEXT_SECONDARY = "#94A3B8"
TEXT_MUTED = "#64748B"

ACCENT = "#3B82F6"
ACCENT_HOVER = "#2563EB"
CYAN = "#06B6D4"

OK_FG = "#22C55E"
OK_BG = "#103223"
WARN_FG = "#F59E0B"
WARN_BG = "#3B280D"
FAIL_FG = "#EF4444"
FAIL_BG = "#3D151B"
INFO_FG = "#38BDF8"
INFO_BG = "#112B42"
NEUTRAL_FG = "#94A3B8"
NEUTRAL_BG = "#263348"

FONT_TITLE = ("Segoe UI", 14, "bold")
FONT_H2 = ("Segoe UI", 11, "bold")
FONT_BODY = ("Segoe UI", 10)
FONT_BODY_BOLD = ("Segoe UI", 10, "bold")
FONT_SMALL = ("Segoe UI", 9)
FONT_MONO = ("Consolas", 10)
FONT_BIG_NUM = ("Segoe UI", 16, "bold")


def level_colors(level: str) -> tuple[str, str]:
    lvl = level.upper()
    if lvl == "OK":
        return OK_FG, OK_BG
    if lvl == "WARN":
        return WARN_FG, WARN_BG
    if lvl == "FAIL":
        return FAIL_FG, FAIL_BG
    if lvl == "INFO":
        return INFO_FG, INFO_BG
    return NEUTRAL_FG, NEUTRAL_BG


def apply_dark_theme(root: tk.Tk) -> ttk.Style:
    root.configure(bg=BG_DARK)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure(".", background=BG_DARK, foreground=TEXT_PRIMARY, font=FONT_BODY)
    style.configure("TFrame", background=BG_DARK)
    style.configure("Card.TFrame", background=BG_CARD)
    style.configure("TLabel", background=BG_DARK, foreground=TEXT_PRIMARY, font=FONT_BODY)
    style.configure("Card.TLabel", background=BG_CARD, foreground=TEXT_PRIMARY, font=FONT_BODY)
    style.configure("Muted.TLabel", background=BG_CARD, foreground=TEXT_SECONDARY, font=FONT_SMALL)

    style.configure(
        "TNotebook",
        background=BG_DARK,
        borderwidth=0,
        tabmargins=[2, 4, 2, 0],
    )
    style.configure(
        "TNotebook.Tab",
        background=BG_CARD,
        foreground=TEXT_SECONDARY,
        padding=[14, 7],
        font=FONT_BODY_BOLD,
        borderwidth=0,
    )
    style.map(
        "TNotebook.Tab",
        background=[("selected", ACCENT), ("active", "#273549")],
        foreground=[("selected", "#FFFFFF"), ("active", TEXT_PRIMARY)],
    )

    style.configure(
        "Accent.TButton",
        background=ACCENT,
        foreground="#FFFFFF",
        font=FONT_BODY_BOLD,
        padding=[12, 6],
        borderwidth=0,
    )
    style.map("Accent.TButton", background=[("active", ACCENT_HOVER), ("disabled", "#334155")])

    style.configure(
        "Secondary.TButton",
        background=BG_CARD,
        foreground=TEXT_PRIMARY,
        font=FONT_BODY_BOLD,
        padding=[10, 6],
        borderwidth=1,
    )
    style.map("Secondary.TButton", background=[("active", "#2B3B52")])

    style.configure(
        "Treeview",
        background=BG_CARD_ALT,
        fieldbackground=BG_CARD_ALT,
        foreground=TEXT_PRIMARY,
        rowheight=26,
        borderwidth=0,
        font=FONT_SMALL,
    )
    style.configure(
        "Treeview.Heading",
        background=BG_CARD,
        foreground=TEXT_SECONDARY,
        font=("Segoe UI", 9, "bold"),
        borderwidth=0,
    )
    style.map("Treeview", background=[("selected", "#1E3A5F")], foreground=[("selected", "#FFFFFF")])

    style.configure(
        "Horizontal.TProgressbar",
        troughcolor=BG_INPUT,
        background=ACCENT,
        thickness=12,
        borderwidth=0,
    )
    return style
