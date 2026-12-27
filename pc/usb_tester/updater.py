"""Lightweight GitHub Releases update checker (non-blocking, silent when offline)."""

from __future__ import annotations

import json
import re
import urllib.request
from dataclasses import dataclass

from .config import APP_VERSION, GITHUB_REPO


@dataclass
class UpdateInfo:
    available: bool = False
    latest_version: str = ""
    url: str = ""
    notes: str = ""


def parse_version(tag: str) -> tuple[int, ...]:
    clean = (tag or "").strip().lstrip("vV")
    nums = [int(x) for x in re.findall(r"\d+", clean)]
    return tuple(nums) if nums else (0,)


def is_newer_version(current: str, latest: str) -> bool:
    c = list(parse_version(current))
    l = list(parse_version(latest))
    n = max(len(c), len(l))
    c.extend([0] * (n - len(c)))
    l.extend([0] * (n - len(l)))
    return tuple(l) > tuple(c)


def check_for_update(
    current_version: str = APP_VERSION,
    repo: str = GITHUB_REPO,
    timeout: float = 3.5,
) -> UpdateInfo:
    api_url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(
        api_url,
        headers={
            "User-Agent": f"USBPortTester/{current_version}",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
        data = json.loads(raw)
        tag = str(data.get("tag_name") or "").strip()
        html_url = str(data.get("html_url") or f"https://github.com/{repo}/releases")
        notes = str(data.get("body") or "")[:300]
        avail = bool(tag) and is_newer_version(current_version, tag)
        return UpdateInfo(
            available=avail,
            latest_version=tag.lstrip("vV"),
            url=html_url,
            notes=notes,
        )
    except Exception:
        return UpdateInfo(available=False)
