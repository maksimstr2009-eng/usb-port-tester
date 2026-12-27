"""Standalone offline HTML / Print-to-PDF diagnostic report generator with inline 24-pin USB-C SVG."""

from __future__ import annotations

import html
import os
import tempfile
import time
import webbrowser
from pathlib import Path
from typing import Any

from .grading import CableGrade, FaultIsolationResult
from .i18n import I18N, LANG_UK
from .line_diagnostics import PinLineStatus, SideObservation, format_pin_detail

# Real physical USB-C 24-pin layout mapped to diagnostic line groups
USBC_TOP_ROW: list[tuple[str, str, str]] = [
    ("A1", "GND", "vbus"),
    ("A2", "TX1+", "tx1"),
    ("A3", "TX1-", "tx1"),
    ("A4", "VBUS", "vbus"),
    ("A5", "CC1", "cc1"),
    ("A6", "D+", "data"),
    ("A7", "D-", "data"),
    ("A8", "SBU1", "sbu"),
    ("A9", "VBUS", "vbus"),
    ("A10", "RX2-", "tx2"),
    ("A11", "RX2+", "tx2"),
    ("A12", "GND", "vbus"),
]

USBC_BOT_ROW: list[tuple[str, str, str]] = [
    ("B12", "GND", "vbus"),
    ("B11", "RX1+", "tx1"),
    ("B10", "RX1-", "tx1"),
    ("B9", "VBUS", "vbus"),
    ("B8", "SBU2", "sbu"),
    ("B7", "D-", "data"),
    ("B6", "D+", "data"),
    ("B5", "CC2", "cc2"),
    ("B4", "VBUS", "vbus"),
    ("B3", "TX2-", "tx2"),
    ("B2", "TX2+", "tx2"),
    ("B1", "GND", "vbus"),
]

_LEVEL_HEX = {
    "OK": "#22c55e",
    "WARN": "#f59e0b",
    "FAIL": "#ef4444",
    "UNTESTED": "#64748b",
    "SBU": "#475569",
}


def render_usbc_24pin_svg(pins: list[PinLineStatus]) -> str:
    """Renders a crisp inline SVG of the 24-pin USB-C receptacle (A1–A12, B12–B1)."""
    status_by_id = {p.pin_id: p.level for p in pins}
    parts = [
        '<svg viewBox="0 0 820 170" width="100%" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="USB-C 24-pin diagram">',
        '<rect x="10" y="12" width="800" height="146" rx="73" fill="#0f172a" stroke="#475569" stroke-width="5"/>',
        '<rect x="34" y="34" width="752" height="102" rx="51" fill="#1e293b" stroke="#334155" stroke-width="2"/>',
        '<rect x="64" y="79" width="692" height="12" rx="6" fill="#0b1220" stroke="#334155" stroke-width="1"/>',
    ]

    x0 = 78
    step = 56
    for idx, (pid, label, grp) in enumerate(USBC_TOP_ROW):
        x = x0 + idx * step
        lvl = "SBU" if grp == "sbu" else status_by_id.get(grp, "UNTESTED")
        color = _LEVEL_HEX.get(lvl, "#64748b")
        parts.append(f'<g data-pin="{pid}">')
        parts.append(f'<rect x="{x}" y="44" width="44" height="28" rx="6" fill="{color}" fill-opacity="0.22" stroke="{color}" stroke-width="2"/>')
        parts.append(f'<text x="{x + 22}" y="57" text-anchor="middle" fill="#f8fafc" font-family="Consolas,monospace" font-size="10" font-weight="bold">{pid}</text>')
        parts.append(f'<text x="{x + 22}" y="68" text-anchor="middle" fill="#e2e8f0" font-family="Segoe UI,sans-serif" font-size="9">{html.escape(label)}</text>')
        parts.append("</g>")

    for idx, (pid, label, grp) in enumerate(USBC_BOT_ROW):
        x = x0 + idx * step
        lvl = "SBU" if grp == "sbu" else status_by_id.get(grp, "UNTESTED")
        color = _LEVEL_HEX.get(lvl, "#64748b")
        parts.append(f'<g data-pin="{pid}">')
        parts.append(f'<rect x="{x}" y="98" width="44" height="28" rx="6" fill="{color}" fill-opacity="0.22" stroke="{color}" stroke-width="2"/>')
        parts.append(f'<text x="{x + 22}" y="111" text-anchor="middle" fill="#f8fafc" font-family="Consolas,monospace" font-size="10" font-weight="bold">{pid}</text>')
        parts.append(f'<text x="{x + 22}" y="122" text-anchor="middle" fill="#e2e8f0" font-family="Segoe UI,sans-serif" font-size="9">{html.escape(label)}</text>')
        parts.append("</g>")

    parts.append("</svg>")
    return "\n".join(parts)


def render_sparkline_svg(values: list[float], color: str, unit: str, title: str) -> str:
    if len(values) < 2:
        return f'<div class="chart-empty">{html.escape(title)}: —</div>'
    w, h = 420, 96
    lo = min(0.0, min(values))
    hi = max(10.0, max(values) * 1.15)
    span = max(1.0, hi - lo)
    pts = []
    for i, v in enumerate(values):
        px = 14 + (i / max(1, len(values) - 1)) * (w - 28)
        py = 24 + (h - 36) - ((v - lo) / span) * (h - 36)
        pts.append(f"{px:.1f},{py:.1f}")
    poly = " ".join(pts)
    return (
        f'<svg viewBox="0 0 {w} {h}" width="100%" xmlns="http://www.w3.org/2000/svg" class="spark">'
        f'<rect width="{w}" height="{h}" rx="8" fill="#0f172a" stroke="#334155"/>'
        f'<text x="14" y="16" fill="#94a3b8" font-family="Segoe UI,sans-serif" font-size="11">{html.escape(title)}</text>'
        f'<text x="{w - 14}" y="16" text-anchor="end" fill="{color}" font-family="Consolas,monospace" font-size="11" font-weight="bold">{values[-1]:.1f} {html.escape(unit)}</text>'
        f'<polyline fill="none" stroke="{color}" stroke-width="2.2" points="{poly}"/>'
        f"</svg>"
    )


def generate_html_report(
    i18n: I18N,
    device_name: str,
    host_port_desc: str,
    ucsi_list: list[str],
    verdict_level: str,
    verdict_title: str,
    verdict_summary: str,
    verdict_cause: str,
    grade: CableGrade,
    pins: list[PinLineStatus],
    side_a: SideObservation | None = None,
    side_b: SideObservation | None = None,
    power_values: list[float] | None = None,
    rtt_values: list[float] | None = None,
    win_errors: list[str] | None = None,
    diff_rows: list[dict[str, str]] | None = None,
    before_label: str = "",
    after_label: str = "",
    isolation: FaultIsolationResult | None = None,
) -> str:
    t = i18n.t
    lang_attr = "uk" if i18n.lang == LANG_UK else "en"
    gen_at = time.strftime("%Y-%m-%d %H:%M:%S")
    v_color = _LEVEL_HEX.get(verdict_level.upper(), "#38bdf8")
    g_color = _LEVEL_HEX.get(grade.level.upper(), "#38bdf8")

    pin_rows_html = []
    st_keys = {"OK": "pin_st_ok", "WARN": "pin_st_warn", "FAIL": "pin_st_fail", "UNTESTED": "pin_st_untested"}
    for p in pins:
        c = _LEVEL_HEX.get(p.level, "#64748b")
        st_lbl = t(st_keys.get(p.level, "pin_st_untested"))
        detail = format_pin_detail(i18n, p)
        pin_rows_html.append(
            f"<tr>"
            f"<td><strong>{html.escape(t(p.name_key))}</strong><br><span class='muted'>{html.escape(t(p.role_key))}</span></td>"
            f"<td><span class='badge' style='border-color:{c};color:{c}'>{html.escape(st_lbl)}</span></td>"
            f"<td>{html.escape(detail)}</td>"
            f"</tr>"
        )

    sides_html = ""
    if (side_a and side_a.captured) or (side_b and side_b.captured):
        def _side_row(label: str, obs: SideObservation | None) -> str:
            if not obs or not obs.captured:
                return f"<tr><td>{html.escape(label)}</td><td colspan='4' class='muted'>—</td></tr>"
            ws = t(obs.win_status_key) if obs.win_status_key else t("badge_no_link")
            err = f"Code {obs.win_pnp_code}" if obs.win_pnp_code else ("OK" if not obs.has_win_error else ws)
            return (
                f"<tr><td><strong>{html.escape(label)}</strong></td>"
                f"<td>{obs.current_ma} mA / {obs.voltage_mv} mV</td>"
                f"<td>{'ON' if obs.usb_connected else 'OFF'} / {'CFG' if obs.usb_configured else 'NO'}</td>"
                f"<td>{html.escape(t(obs.speed_key))}</td>"
                f"<td>{html.escape(err)}</td></tr>"
            )
        sides_html = (
            f"<section><h2>{html.escape(t('html_sec_sides'))}</h2>"
            f"<table><thead><tr><th>Side</th><th>VBUS</th><th>USB_STATE</th><th>Speed</th><th>PnP</th></tr></thead>"
            f"<tbody>{_side_row(t('wiz_col_a'), side_a)}{_side_row(t('wiz_col_b'), side_b)}</tbody></table></section>"
        )

    err_html = ""
    if win_errors:
        items = "".join(f"<li>{html.escape(e)}</li>" for e in win_errors)
        err_html = f"<section><h2>{html.escape(t('html_sec_errors'))}</h2><ul class='errs'>{items}</ul></section>"

    diff_html = ""
    if diff_rows or isolation:
        iso_block = ""
        if isolation:
            ic = _LEVEL_HEX.get(isolation.level, "#38bdf8")
            iso_block = (
                f"<div class='iso-box' style='border-left:4px solid {ic}'>"
                f"<div class='iso-t' style='color:{ic}'>{html.escape(t(isolation.title_key, **isolation.params))}</div>"
                f"<div>{html.escape(t(isolation.detail_key, **isolation.params))}</div></div>"
            )
        tbl_block = ""
        if diff_rows:
            drows = []
            for r in diff_rows:
                cls = "better" if r["trend"] == "better" else ("worse" if r["trend"] == "worse" else "")
                drows.append(
                    f"<tr><td>{html.escape(t(r['metric_key']))}</td>"
                    f"<td>{html.escape(r['before'])}</td>"
                    f"<td>{html.escape(r['after'])}</td>"
                    f"<td class='{cls}'><strong>{html.escape(r['delta'])}</strong></td></tr>"
                )
            tbl_block = (
                f"<table><thead><tr><th>{html.escape(t('hist_diff_metric'))}</th>"
                f"<th>{html.escape(before_label or t('hist_diff_before'))}</th>"
                f"<th>{html.escape(after_label or t('hist_diff_after'))}</th>"
                f"<th>{html.escape(t('hist_diff_delta'))}</th></tr></thead>"
                f"<tbody>{''.join(drows)}</tbody></table>"
            )
        diff_html = f"<section><h2>{html.escape(t('html_sec_diff'))}</h2>{iso_block}{tbl_block}</section>"

    pwr_svg = render_sparkline_svg(power_values or [], "#22c55e", "mA", t("graph_power_title"))
    rtt_svg = render_sparkline_svg(rtt_values or [], "#06b6d4", "ms", t("graph_rtt_title"))
    ucsi_txt = ", ".join(ucsi_list) if ucsi_list else t("no")

    return f"""<!DOCTYPE html>
<html lang="{lang_attr}">
<head>
<meta charset="utf-8"/>
<title>{html.escape(t('html_report_title'))}</title>
<style>
  body {{ font-family: 'Segoe UI', system-ui, sans-serif; background:#0b1220; color:#f1f5f9; margin:0; padding:24px; line-height:1.45; }}
  .wrap {{ max-width:960px; margin:0 auto; }}
  header {{ display:flex; justify-content:space-between; align-items:center; background:#1e293b; border:1px solid #334155; border-radius:14px; padding:18px 22px; margin-bottom:16px; }}
  h1 {{ margin:0 0 4px 0; font-size:22px; }}
  h2 {{ margin:0 0 10px 0; font-size:15px; color:#cbd5e1; }}
  .muted {{ color:#94a3b8; font-size:12px; }}
  .grade {{ text-align:center; border:2px solid {g_color}; border-radius:12px; padding:8px 18px; min-width:84px; }}
  .grade-num {{ font-size:28px; font-weight:800; color:{g_color}; line-height:1; }}
  .print-btn {{ background:#3b82f6; color:#fff; border:0; border-radius:8px; padding:8px 14px; font-weight:600; cursor:pointer; margin-top:8px; }}
  .verdict {{ background:#1e293b; border:1px solid {v_color}; border-left:6px solid {v_color}; border-radius:12px; padding:14px 18px; margin-bottom:16px; }}
  .verdict h3 {{ margin:0 0 4px 0; color:{v_color}; font-size:16px; }}
  section {{ background:#1e293b; border:1px solid #334155; border-radius:12px; padding:14px 18px; margin-bottom:14px; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ text-align:left; padding:8px 10px; border-bottom:1px solid #334155; vertical-align:top; }}
  th {{ color:#94a3b8; font-size:12px; }}
  .badge {{ display:inline-block; padding:2px 8px; border:1px solid; border-radius:999px; font-size:11px; font-weight:700; }}
  .charts {{ display:grid; grid-template-columns:1fr 1fr; gap:12px; }}
  .chart-empty {{ background:#0f172a; border:1px dashed #334155; border-radius:8px; padding:24px; text-align:center; color:#64748b; font-size:12px; }}
  .errs {{ margin:0; padding-left:18px; color:#fca5a5; }}
  .iso-box {{ background:#0f172a; padding:10px 14px; border-radius:8px; margin-bottom:12px; }}
  .iso-t {{ font-weight:700; margin-bottom:4px; }}
  .better {{ color:#22c55e; }} .worse {{ color:#ef4444; }}
  @media print {{
    body {{ background:#fff; color:#0f172a; padding:8px; }}
    header, section, .verdict {{ background:#fff; border-color:#cbd5e1; color:#0f172a; }}
    th, td {{ border-color:#cbd5e1; }}
    .print-btn {{ display:none; }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>{html.escape(t('html_report_title'))}</h1>
      <div class="muted">{html.escape(t('html_generated_at'))}: {html.escape(gen_at)}</div>
      <div class="muted">{html.escape(device_name or t('unknown'))} · {html.escape(host_port_desc)} · USB4/UCSI: {html.escape(ucsi_txt)}</div>
      <button class="print-btn" onclick="window.print()">{html.escape(t('html_print_btn'))}</button>
    </div>
    <div class="grade">
      <div class="grade-num">{html.escape(grade.grade)}</div>
      <div class="muted">{grade.score}/100</div>
    </div>
  </header>

  <div class="verdict">
    <h3>[{html.escape(verdict_level)}] {html.escape(verdict_title)}</h3>
    <div>{html.escape(verdict_summary)}</div>
    <div class="muted" style="margin-top:4px">{html.escape(verdict_cause)}</div>
  </div>

  <section>
    <h2>{html.escape(t('html_sec_diagram'))}</h2>
    {render_usbc_24pin_svg(pins)}
  </section>

  <section>
    <h2>{html.escape(t('html_sec_pins'))}</h2>
    <table><tbody>{''.join(pin_rows_html)}</tbody></table>
  </section>

  {sides_html}
  {diff_html}

  <section>
    <h2>{html.escape(t('html_sec_power'))}</h2>
    <div class="charts">{pwr_svg}{rtt_svg}</div>
  </section>

  {err_html}
</div>
</body>
</html>"""


def save_and_open_html_report(html_content: str, open_browser: bool = True) -> Path:
    stamp = time.strftime("%Y%m%d_%H%M%S")
    path = Path(tempfile.gettempdir()) / f"USBPortTester_Report_{stamp}.html"
    path.write_text(html_content, encoding="utf-8")
    if open_browser:
        try:
            webbrowser.open(path.as_uri())
        except Exception:
            pass
    return path
