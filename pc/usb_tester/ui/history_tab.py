"""Tab 6: Cable/Port Comparator, Fault Isolation Matrix, and SQLite Before/After History."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from ..i18n import I18N
from ..test_engine import DiagnosticEngine, EngineState
from .theme import (
    BG_CARD,
    BG_CARD_ALT,
    BG_DARK,
    BG_INPUT,
    BORDER,
    FAIL_BG,
    FAIL_FG,
    FONT_BODY,
    FONT_BODY_BOLD,
    FONT_H2,
    FONT_MONO,
    FONT_SMALL,
    INFO_FG,
    OK_BG,
    OK_FG,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    WARN_BG,
    WARN_FG,
    level_colors,
)


class HistoryTab(tk.Frame):
    def __init__(
        self,
        parent: tk.Misc,
        engine: DiagnosticEngine,
        i18n: I18N,
        toast_cb: Callable[[str, str], None],
    ) -> None:
        super().__init__(parent, bg=BG_DARK, padx=10, pady=8)
        self.engine = engine
        self.i18n = i18n
        self._toast = toast_cb
        self._last_compare_ids: tuple[int, int] | None = None

        self._build_ui()

    def _build_ui(self) -> None:
        # Save Snapshot Card
        save_card = tk.Frame(self, bg=BG_CARD, padx=12, pady=10, highlightbackground=BORDER, highlightthickness=1)
        save_card.pack(fill="x", pady=(0, 8))

        self.lbl_save_title = tk.Label(save_card, text="", bg=BG_CARD, fg=TEXT_PRIMARY, font=FONT_H2, anchor="w")
        self.lbl_save_title.pack(fill="x", pady=(0, 6))

        row = tk.Frame(save_card, bg=BG_CARD)
        row.pack(fill="x")

        self.lbl_name = tk.Label(row, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=FONT_SMALL)
        self.lbl_name.pack(side="left")
        self.var_name = tk.StringVar()
        tk.Entry(row, textvariable=self.var_name, bg=BG_INPUT, fg=TEXT_PRIMARY, insertbackground=TEXT_PRIMARY, relief="flat", width=18, font=FONT_BODY).pack(side="left", padx=(4, 10), ipady=3)

        self.lbl_cable = tk.Label(row, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=FONT_SMALL)
        self.lbl_cable.pack(side="left")
        self.var_cable = tk.StringVar()
        tk.Entry(row, textvariable=self.var_cable, bg=BG_INPUT, fg=TEXT_PRIMARY, insertbackground=TEXT_PRIMARY, relief="flat", width=16, font=FONT_BODY).pack(side="left", padx=(4, 10), ipady=3)

        self.lbl_port = tk.Label(row, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=FONT_SMALL)
        self.lbl_port.pack(side="left")
        self.var_port = tk.StringVar()
        tk.Entry(row, textvariable=self.var_port, bg=BG_INPUT, fg=TEXT_PRIMARY, insertbackground=TEXT_PRIMARY, relief="flat", width=16, font=FONT_BODY).pack(side="left", padx=(4, 10), ipady=3)

        self.btn_save = ttk.Button(row, text="", style="Accent.TButton", command=self._save_run)
        self.btn_save.pack(side="right")

        # Saved runs table
        tbl_wrap = tk.Frame(self, bg=BG_DARK)
        tbl_wrap.pack(fill="both", expand=True)

        cols = ("date", "label", "cable", "port", "grade", "verdict")
        self.tree = ttk.Treeview(tbl_wrap, columns=cols, show="headings", selectmode="extended", height=8)
        vsb = ttk.Scrollbar(tbl_wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")

        widths = {"date": 135, "label": 160, "cable": 130, "port": 130, "grade": 75, "verdict": 360}
        for c in cols:
            self.tree.column(c, width=widths[c], anchor="w")
        self.tree.tag_configure("OK", background=OK_BG, foreground=OK_FG)
        self.tree.tag_configure("WARN", background=WARN_BG, foreground=WARN_FG)
        self.tree.tag_configure("FAIL", background=FAIL_BG, foreground=FAIL_FG)

        # Action bar
        bar = tk.Frame(self, bg=BG_DARK, pady=7)
        bar.pack(fill="x")
        self.lbl_iso_title = tk.Label(bar, text="", bg=BG_DARK, fg=TEXT_SECONDARY, font=FONT_SMALL)
        self.lbl_iso_title.pack(side="left")

        self.btn_del = ttk.Button(bar, text="", style="Secondary.TButton", command=self._delete_selected)
        self.btn_del.pack(side="right", padx=(4, 0))
        self.btn_html = ttk.Button(bar, text="", style="Secondary.TButton", command=self._open_html_diff)
        self.btn_html.pack(side="right", padx=4)
        self.btn_diff = ttk.Button(bar, text="", style="Secondary.TButton", command=self._show_diff)
        self.btn_diff.pack(side="right", padx=4)
        self.btn_iso = ttk.Button(bar, text="", style="Accent.TButton", command=self._run_isolation)
        self.btn_iso.pack(side="right", padx=4)

        # Fault isolation verdict banner
        self.iso_box = tk.Frame(self, bg=BG_CARD, padx=12, pady=8, highlightbackground=BORDER, highlightthickness=1)
        self.iso_box.pack(fill="x", pady=(0, 6))
        self.lbl_iso_res_title = tk.Label(self.iso_box, text="—", bg=BG_CARD, fg=INFO_FG, font=FONT_BODY_BOLD, anchor="w")
        self.lbl_iso_res_title.pack(fill="x")
        self.lbl_iso_res_detail = tk.Label(self.iso_box, text="", bg=BG_CARD, fg=TEXT_SECONDARY, font=FONT_SMALL, anchor="w", justify="left", wraplength=960)
        self.lbl_iso_res_detail.pack(fill="x")

        # Diff table
        diff_cols = ("metric", "before", "after", "delta")
        self.diff_tree = ttk.Treeview(self, columns=diff_cols, show="headings", height=6)
        self.diff_tree.pack(fill="x")
        for c, w in (("metric", 280), ("before", 180), ("after", 180), ("delta", 180)):
            self.diff_tree.column(c, width=w, anchor="w")
        self.diff_tree.tag_configure("better", foreground=OK_FG, background=BG_CARD_ALT)
        self.diff_tree.tag_configure("worse", foreground=FAIL_FG, background=BG_CARD_ALT)
        self.diff_tree.tag_configure("neutral", foreground=TEXT_PRIMARY, background=BG_CARD_ALT)

    def retranslate(self) -> None:
        t = self.i18n.t
        self.lbl_save_title.configure(text=t("hist_save_title"))
        self.lbl_name.configure(text=t("hist_lbl_name"))
        self.lbl_cable.configure(text=t("hist_lbl_cable"))
        self.lbl_port.configure(text=t("hist_lbl_port"))
        self.btn_save.configure(text=t("btn_save_run"))
        self.lbl_iso_title.configure(text=t("iso_title"))
        self.btn_iso.configure(text=t("iso_btn_run"))
        self.btn_diff.configure(text=t("iso_btn_diff"))
        self.btn_html.configure(text=t("iso_btn_html"))
        self.btn_del.configure(text=t("iso_btn_delete"))

        for c, ck in (
            ("date", "hist_col_date"),
            ("label", "hist_col_label"),
            ("cable", "hist_col_cable"),
            ("port", "hist_col_port"),
            ("grade", "hist_col_grade"),
            ("verdict", "hist_col_verdict"),
        ):
            self.tree.heading(c, text=t(ck))

        for c, ck in (
            ("metric", "hist_diff_metric"),
            ("before", "hist_diff_before"),
            ("after", "hist_diff_after"),
            ("delta", "hist_diff_delta"),
        ):
            self.diff_tree.heading(c, text=t(ck))

    def render(self, st: EngineState) -> None:
        t = self.i18n.t
        prev_sel = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        for r in st.history_runs:
            iid = str(r["id"])
            lvl = str(r.get("verdict_level", "INFO")).upper()
            tag = (lvl,) if lvl in ("OK", "WARN", "FAIL") else ()
            v_title = t(r["verdict_title_key"]) if r.get("verdict_title_key") else ""
            summary = f"{v_title} · {r.get('current_ma', 0)} mA · {t(r.get('speed_key', 'speed_unknown'))}"
            grade_str = f"{r.get('grade', '—')} ({r.get('score', 0)})"
            self.tree.insert(
                "",
                "end",
                iid=iid,
                values=(
                    r.get("created_at", ""),
                    r.get("label", ""),
                    r.get("cable_tag", "") or "—",
                    r.get("pc_port_tag", "") or "—",
                    grade_str,
                    summary,
                ),
                tags=tag,
            )
            if iid in prev_sel:
                self.tree.selection_add(iid)

    def _get_selected_ids(self) -> list[int]:
        return [int(x) for x in self.tree.selection()]

    def _save_run(self) -> None:
        lbl = self.var_name.get().strip() or self.i18n.t("hist_col_label")
        rid = self.engine.save_current_run(lbl, self.var_cable.get(), self.var_port.get())
        self._toast(self.i18n.t("hist_saved_toast", label=lbl) + f" (#{rid})", OK_FG)
        self.var_name.set("")

    def _delete_selected(self) -> None:
        ids = self._get_selected_ids()
        for rid in ids:
            self.engine.delete_history_run(rid)

    def _run_isolation(self) -> None:
        ids = self._get_selected_ids()
        if len(ids) != 2:
            self._toast(self.i18n.t("iso_need_two"), WARN_FG)
            return
        self._last_compare_ids = (ids[0], ids[1])
        iso = self.engine.isolate_runs(ids[0], ids[1])
        if not iso:
            return
        fg, bg = level_colors(iso.level)
        self.iso_box.configure(bg=bg, highlightbackground=fg)
        self.lbl_iso_res_title.configure(text=self.i18n.t(iso.title_key, **iso.params), bg=bg, fg=fg)
        self.lbl_iso_res_detail.configure(text=self.i18n.t(iso.detail_key, **iso.params), bg=bg, fg=TEXT_PRIMARY)

    def _show_diff(self) -> None:
        ids = self._get_selected_ids()
        if len(ids) != 2:
            self._toast(self.i18n.t("iso_need_two"), WARN_FG)
            return
        a, b = sorted(ids)
        self._last_compare_ids = (a, b)
        res = self.engine.diff_runs(a, b)
        if not res:
            return
        rb, ra, rows = res
        t = self.i18n.t
        self.diff_tree.heading("before", text=f"{rb['label']} ({rb['cable_tag'] or '—'})")
        self.diff_tree.heading("after", text=f"{ra['label']} ({ra['cable_tag'] or '—'})")
        self.diff_tree.delete(*self.diff_tree.get_children())
        for r in rows:
            self.diff_tree.insert(
                "",
                "end",
                values=(t(r["metric_key"]), r["before"], r["after"], r["delta"]),
                tags=(r["trend"],),
            )
        self._run_isolation()

    def _open_html_diff(self) -> None:
        ids = self._get_selected_ids()
        cmp_pair = tuple(sorted(ids[:2])) if len(ids) >= 2 else self._last_compare_ids
        self.engine.open_html_report(compare_ids=cmp_pair)  # type: ignore[arg-type]
        self._toast(self.i18n.t("toast_html_opened"), OK_FG)
