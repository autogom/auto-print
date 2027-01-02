"""자동 업데이트 패키지 추출·검증 및 교체 스크립트 단위 테스트."""

from __future__ import annotations

import io
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from auto_print.api_client import AutogomApiClient, UpdateInfo  # noqa: E402
from auto_print.updater import (  # noqa: E402
    UpdateError,
    build_macos_update_script,
    build_windows_update_script,
    download_and_prepare_update,
    format_file_size,
    prepare_update_payload,
    resolve_target_install_path,
)


def _make_stream_response(payload: bytes, filename: str = "") -> MagicMock:
    buf = io.BytesIO(payload)
    resp = MagicMock()
    resp.status = 200
    resp.headers = {
        "Content-Length": str(len(payload)),
        "Content-Disposition": f'attachment; filename="{filename}"' if filename else "",
    }
    resp.read.side_effect = buf.read
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


class TestUpdater(unittest.TestCase):
    def test_format_file_size(self) -> None:
        self.assertEqual(format_file_size(0), "")
        self.assertEqual(format_file_size(512), "512 B")
        self.assertEqual(format_file_size(2048), "2.0 KB")
        self.assertEqual(format_file_size(5 * 1024 * 1024), "5.0 MB")

    def test_prepare_windows_zip_ignores_sumatra_and_picks_autoprint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp)
            zip_path = work_dir / "auto-print-1.1.0-windows.zip"
            with zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr("resources/bin/SumatraPDF.exe", b"sumatra")
                zf.writestr("AutoPrint-1.1.0.exe", b"autoprint-binary")
                zf.writestr("THIRD_PARTY_LICENSES.md", b"license")

            prepared = prepare_update_payload(
                downloaded_file=zip_path,
                version="1.1.0",
                work_dir=work_dir,
                platform_name="Windows",
            )
            self.assertFalse(prepared.is_macos_bundle)
            self.assertEqual(prepared.payload_path.name, "AutoPrint-1.1.0.exe")
            self.assertTrue(prepared.payload_path.is_file())

    def test_prepare_windows_direct_exe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp)
            exe_path = work_dir / "AutoPrint-1.1.0.exe"
            exe_path.write_bytes(b"MZ-fake-exe")

            prepared = prepare_update_payload(
                downloaded_file=exe_path,
                version="1.1.0",
                work_dir=work_dir,
                platform_name="Windows",
            )
            self.assertEqual(prepared.payload_path, exe_path)

    def test_prepare_macos_zip_extracts_app_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp)
            zip_path = work_dir / "auto-print-1.1.0-macos.zip"
            with zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr("AutoPrint-1.1.0.app/Contents/Info.plist", b"<plist/>")
                zf.writestr("AutoPrint-1.1.0.app/Contents/MacOS/AutoPrint", b"bin")

            prepared = prepare_update_payload(
                downloaded_file=zip_path,
                version="1.1.0",
                work_dir=work_dir,
                platform_name="macOS",
            )
            self.assertTrue(prepared.is_macos_bundle)
            self.assertEqual(prepared.payload_path.name, "AutoPrint-1.1.0.app")
            self.assertTrue(prepared.payload_path.is_dir())

    def test_prepare_rejects_zip_slip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work_dir = Path(tmp)
            zip_path = work_dir / "evil.zip"
            with zipfile.ZipFile(zip_path, "w") as zf:
                zf.writestr("../escape.exe", b"bad")

            with self.assertRaises(UpdateError):
                prepare_update_payload(
                    downloaded_file=zip_path,
                    version="1.1.0",
                    work_dir=work_dir,
                    platform_name="Windows",
                )

    def test_resolve_target_install_path(self) -> None:
        # 고정 이름(AutoPrint.exe / AutoPrint.app)은 기존 이름 유지
        self.assertEqual(
            resolve_target_install_path(Path("/apps/AutoPrint.exe"), Path("/tmp/AutoPrint-1.1.0.exe")),
            Path("/apps/AutoPrint.exe"),
        )
        # 버전 포함 이름은 새 버전 이름으로 교체
        self.assertEqual(
            resolve_target_install_path(Path("/apps/AutoPrint-1.0.0.exe"), Path("/tmp/AutoPrint-1.1.0.exe")),
            Path("/apps/AutoPrint-1.1.0.exe"),
        )
        self.assertEqual(
            resolve_target_install_path(Path("/Applications/AutoPrint.app"), Path("/tmp/AutoPrint-1.1.0.app")),
            Path("/Applications/AutoPrint.app"),
        )

    def test_build_windows_and_macos_scripts(self) -> None:
        win_script = build_windows_update_script(
            pid=1234,
            current_exe=Path("C:/Apps/AutoPrint-1.0.0.exe"),
            new_exe=Path("C:/Temp/AutoPrint-1.1.0.exe"),
            target_exe=Path("C:/Apps/AutoPrint-1.1.0.exe"),
            work_dir=Path("C:/Temp/update"),
            parent_pid=1000,
        )
        self.assertIn("$waitPids = @(1234, 1000)", win_script)
        self.assertIn("Copy-Item -LiteralPath $newExe -Destination $targetExe -Force", win_script)
        self.assertIn("Start-Process -FilePath $targetExe", win_script)

        mac_script = build_macos_update_script(
            pid=5678,
            current_app=Path("/Applications/AutoPrint-1.0.0.app"),
            new_app=Path("/tmp/update/AutoPrint-1.1.0.app"),
            target_app=Path("/Applications/AutoPrint-1.1.0.app"),
            work_dir=Path("/tmp/update"),
        )
        self.assertIn("PID=5678", mac_script)
        self.assertIn('open -n "$TARGET_APP"', mac_script)
        self.assertIn("com.apple.quarantine", mac_script)

    @patch("urllib.request.urlopen")
    def test_download_and_prepare_update_streams_progress(self, mock_urlopen: MagicMock) -> None:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("AutoPrint-1.1.0.exe", b"binary-content" * 100)
        zip_bytes = buf.getvalue()
        mock_urlopen.return_value = _make_stream_response(zip_bytes, "auto-print-1.1.0-windows.zip")

        client = AutogomApiClient(base_url="http://localhost:8080")
        info = UpdateInfo(
            ok=True,
            program_slug="auto-print",
            program_name="Auto Print",
            latest_version="1.1.0",
            current_version="1.0.0",
            has_update=True,
            release_notes="업데이트",
            file_name="auto-print-1.1.0-windows.zip",
            file_size=len(zip_bytes),
            download_url="http://localhost:8080/api/releases/2/download",
            github_url="",
            released_at="",
        )
        progress_events: list[tuple[int, int]] = []
        prepared = download_and_prepare_update(
            client,
            info,
            progress_cb=lambda d, t: progress_events.append((d, t)),
            platform_name="Windows",
        )
        try:
            self.assertEqual(prepared.payload_path.name, "AutoPrint-1.1.0.exe")
            self.assertTrue(len(progress_events) >= 1)
            self.assertEqual(progress_events[-1][0], len(zip_bytes))
        finally:
            import shutil

            shutil.rmtree(prepared.work_dir, ignore_errors=True)

    @patch("urllib.request.urlopen")
    def test_download_cancellation(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _make_stream_response(b"x" * 1024, "auto-print-1.1.0-windows.zip")
        client = AutogomApiClient(base_url="http://localhost:8080")
        cancel_event = threading.Event()
        cancel_event.set()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(InterruptedError):
                client.download_file(
                    "http://localhost:8080/api/releases/2/download",
                    Path(tmp) / "out.zip",
                    cancel_event=cancel_event,
                )


if __name__ == "__main__":
    unittest.main()
