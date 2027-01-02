"""다중 폴더 설정 저장/마이그레이션 단위 테스트."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from auto_print.config import (  # noqa: E402
    IMAGE_EXTENSIONS,
    PDF_EXTENSIONS,
    TEXT_EXTENSIONS,
    UserSettings,
    load_settings,
    resolve_enabled_extensions,
    save_settings,
)


class TestConfigMultiFolder(unittest.TestCase):
    def test_save_and_load_multiple_folders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings_path = Path(tmp) / "settings.json"
            s = UserSettings(
                watch_folders=["/tmp/folder_a", "/tmp/folder_b"],
                filename_prefix="[완료]_",
            )
            save_settings(s, path=settings_path)

            loaded = load_settings(path=settings_path)
            self.assertEqual(loaded.watch_folders, ["/tmp/folder_a", "/tmp/folder_b"])
            self.assertEqual(loaded.filename_prefix, "[완료]_")

    def test_migrate_legacy_single_watch_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings_path = Path(tmp) / "settings.json"
            settings_path.write_text(
                json.dumps({"watch_folder": "/tmp/legacy_folder", "filename_prefix": "[DONE]_"}),
                encoding="utf-8",
            )
            loaded = load_settings(path=settings_path)
            self.assertEqual(loaded.watch_folders, ["/tmp/legacy_folder"])
            self.assertEqual(loaded.filename_prefix, "[DONE]_")
            self.assertFalse(loaded.install_telemetry_sent)
            self.assertEqual(loaded.enabled_file_groups, ["pdf"])

    def test_install_telemetry_sent_persists(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings_path = Path(tmp) / "settings.json"
            s = UserSettings(install_telemetry_sent=True)
            save_settings(s, path=settings_path)

            loaded = load_settings(path=settings_path)
            self.assertTrue(loaded.install_telemetry_sent)

    def test_enabled_file_groups_persists_and_resolves(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings_path = Path(tmp) / "settings.json"
            s = UserSettings(enabled_file_groups=["pdf", "image", "text"])
            save_settings(s, path=settings_path)

            loaded = load_settings(path=settings_path)
            self.assertEqual(loaded.enabled_file_groups, ["pdf", "image", "text"])

            exts = resolve_enabled_extensions(loaded.enabled_file_groups)
            for ext in (*PDF_EXTENSIONS, *IMAGE_EXTENSIONS, *TEXT_EXTENSIONS):
                self.assertIn(ext, exts)

    def test_invalid_file_groups_fallback_to_pdf(self) -> None:
        self.assertEqual(resolve_enabled_extensions(["unknown"]), PDF_EXTENSIONS)
        self.assertEqual(resolve_enabled_extensions([]), PDF_EXTENSIONS)


if __name__ == "__main__":
    unittest.main()
