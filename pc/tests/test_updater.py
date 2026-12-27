"""Tests for GitHub Releases updater version parsing and offline resilience."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from usb_tester.updater import check_for_update, is_newer_version, parse_version


class TestUpdater(unittest.TestCase):
    def test_version_parsing_and_comparison(self) -> None:
        self.assertEqual(parse_version("v3.0"), (3, 0))
        self.assertEqual(parse_version("3.1.2"), (3, 1, 2))
        self.assertTrue(is_newer_version("2.0", "v3.0"))
        self.assertTrue(is_newer_version("3.0", "3.0.1"))
        self.assertFalse(is_newer_version("3.0", "v3.0"))
        self.assertFalse(is_newer_version("3.1", "v3.0"))

    def test_offline_returns_unavailable_safely(self) -> None:
        info = check_for_update("3.0", repo="invalid/nonexistent-repo-xyz", timeout=0.4)
        self.assertFalse(info.available)


if __name__ == "__main__":
    unittest.main()
