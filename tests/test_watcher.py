"""하이브리드 폴더 감시(신규 파일, 덮어쓰기, 삭제 후 재추가 감지) 단위 테스트."""

from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from auto_print.printer import PrintOptions, PrintResult  # noqa: E402


class TestWatcherHybridDetection(unittest.TestCase):
    def _import_watcher(self):
        try:
            from auto_print.watcher import AutoPrintWatcher, WatchConfig

            return AutoPrintWatcher, WatchConfig
        except ImportError:
            self.skipTest("watchdog가 현재 파이썬 환경에 설치되어 있지 않습니다.")

    def test_new_pdf_detected_and_printed_via_poller(self) -> None:
        AutoPrintWatcher, WatchConfig = self._import_watcher()

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            old_pdf = folder / "existing.pdf"
            old_pdf.write_bytes(b"%PDF-1.4 old")

            printed_files: list[str] = []

            def fake_print(pdf_path: Path, _opts: PrintOptions) -> PrintResult:
                printed_files.append(pdf_path.name)
                return PrintResult(True, "ok", ["lp"])

            cfg = WatchConfig(
                folders=(folder,),
                prefix="[출력완료]_",
                existing_file_mode="new_only",
                print_options=PrintOptions(printer_name="TestPrinter"),
                stability_seconds=0.1,
                poll_interval_seconds=0.2,
            )

            with patch("auto_print.watcher.print_pdf", side_effect=fake_print):
                watcher = AutoPrintWatcher(
                    config=cfg,
                    on_log=lambda _lvl, _msg: None,
                    on_stats=lambda _p, _q, _f: None,
                )
                watcher.start()
                try:
                    new_pdf = folder / "new_order.pdf"
                    new_pdf.write_bytes(b"%PDF-1.4 new")

                    deadline = time.monotonic() + 3.0
                    while time.monotonic() < deadline:
                        if (folder / "[출력완료]_new_order.pdf").exists():
                            break
                        time.sleep(0.1)
                finally:
                    watcher.stop()

            self.assertEqual(printed_files, ["new_order.pdf"])
            self.assertTrue((folder / "[출력완료]_new_order.pdf").exists())
            self.assertTrue(old_pdf.exists())

    def test_overwritten_existing_pdf_is_detected_and_printed(self) -> None:
        AutoPrintWatcher, WatchConfig = self._import_watcher()

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            same_pdf = folder / "order.pdf"
            same_pdf.write_bytes(b"%PDF-1.4 original")

            printed_files: list[str] = []

            def fake_print(pdf_path: Path, _opts: PrintOptions) -> PrintResult:
                printed_files.append(pdf_path.name)
                return PrintResult(True, "ok", ["lp"])

            cfg = WatchConfig(
                folders=(folder,),
                prefix="[출력완료]_",
                existing_file_mode="new_only",
                print_options=PrintOptions(printer_name="TestPrinter"),
                stability_seconds=0.1,
                poll_interval_seconds=0.2,
            )

            with patch("auto_print.watcher.print_pdf", side_effect=fake_print):
                watcher = AutoPrintWatcher(
                    config=cfg,
                    on_log=lambda _lvl, _msg: None,
                    on_stats=lambda _p, _q, _f: None,
                )
                watcher.start()
                try:
                    time.sleep(0.3)
                    # 기존 파일과 같은 이름으로 새 내용 덮어쓰기
                    same_pdf.write_bytes(b"%PDF-1.4 overwritten with new content")

                    deadline = time.monotonic() + 3.0
                    while time.monotonic() < deadline:
                        if (folder / "[출력완료]_order.pdf").exists():
                            break
                        time.sleep(0.1)
                finally:
                    watcher.stop()

            self.assertEqual(printed_files, ["order.pdf"])
            self.assertTrue((folder / "[출력완료]_order.pdf").exists())

    def test_deleted_and_recreated_same_name_pdf_is_detected(self) -> None:
        AutoPrintWatcher, WatchConfig = self._import_watcher()

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            same_pdf = folder / "daily.pdf"
            same_pdf.write_bytes(b"%PDF-1.4 old")

            printed_files: list[str] = []

            def fake_print(pdf_path: Path, _opts: PrintOptions) -> PrintResult:
                printed_files.append(pdf_path.name)
                return PrintResult(True, "ok", ["lp"])

            cfg = WatchConfig(
                folders=(folder,),
                prefix="[출력완료]_",
                existing_file_mode="new_only",
                print_options=PrintOptions(printer_name="TestPrinter"),
                stability_seconds=0.1,
                poll_interval_seconds=0.2,
            )

            with patch("auto_print.watcher.print_pdf", side_effect=fake_print):
                watcher = AutoPrintWatcher(
                    config=cfg,
                    on_log=lambda _lvl, _msg: None,
                    on_stats=lambda _p, _q, _f: None,
                )
                watcher.start()
                try:
                    same_pdf.unlink()
                    time.sleep(0.6)  # 폴링 사이클이 삭제를 스냅샷에서 제거
                    same_pdf.write_bytes(b"%PDF-1.4 old")

                    deadline = time.monotonic() + 3.0
                    while time.monotonic() < deadline:
                        if (folder / "[출력완료]_daily.pdf").exists():
                            break
                        time.sleep(0.1)
                finally:
                    watcher.stop()

            self.assertEqual(printed_files, ["daily.pdf"])
            self.assertTrue((folder / "[출력완료]_daily.pdf").exists())


if __name__ == "__main__":
    unittest.main()
