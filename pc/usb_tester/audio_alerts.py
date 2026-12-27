"""Non-blocking Windows audio alert helper (winsound.Beep) for contact drops and completed steps."""

from __future__ import annotations

import sys
import threading
import time


class AudioAlertManager:
    def __init__(self, muted: bool = False, cooldown_s: float = 0.45) -> None:
        self.muted = muted
        self.cooldown_s = cooldown_s
        self._last_ts = 0.0
        self._lock = threading.Lock()

    def _can_play(self) -> bool:
        if self.muted or sys.platform != "win32":
            return False
        now = time.monotonic()
        with self._lock:
            if now - self._last_ts < self.cooldown_s:
                return False
            self._last_ts = now
            return True

    def _beep_seq(self, tones: list[tuple[int, int]]) -> None:
        def _worker() -> None:
            try:
                import winsound

                for freq, dur in tones:
                    winsound.Beep(freq, dur)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def alert_drop(self) -> None:
        if not self._can_play():
            return
        self._beep_seq([(620, 75), (420, 110)])

    def alert_ok(self) -> None:
        if not self._can_play():
            return
        self._beep_seq([(1050, 80)])
