"""오토곰 공개 API 클라이언트 단위 테스트."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from auto_print.api_client import AutogomApiClient, resolve_api_url  # noqa: E402

TEST_BASE_URL = "http://localhost:8080"


def _mock_response(data: dict, status: int = 200) -> MagicMock:
    resp = MagicMock()
    resp.status = status
    resp.read.return_value = json.dumps(data).encode("utf-8")
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


class TestAutogomApiClient(unittest.TestCase):
    def setUp(self) -> None:
        self.client = AutogomApiClient(
            base_url=TEST_BASE_URL,
            program_slug="auto-print",
            app_version="1.0.0",
            timeout=4.0,
        )

    def test_resolve_api_url(self) -> None:
        self.assertEqual(
            resolve_api_url("/uploads/banner.png", TEST_BASE_URL),
            f"{TEST_BASE_URL}/uploads/banner.png",
        )
        self.assertEqual(
            resolve_api_url(f"{TEST_BASE_URL}/img.png", TEST_BASE_URL),
            f"{TEST_BASE_URL}/img.png",
        )

    @patch("urllib.request.urlopen")
    def test_send_start_telemetry_contains_no_pii(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response({"ok": True})

        ok = self.client.send_start_telemetry(platform_name="macOS")
        self.assertTrue(ok)

        req = mock_urlopen.call_args.args[0]
        self.assertEqual(req.full_url, f"{TEST_BASE_URL}/api/telemetry/start")
        self.assertEqual(req.get_method(), "POST")
        body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(
            body,
            {
                "program_slug": "auto-print",
                "version": "1.0.0",
                "platform": "macOS",
            },
        )

    @patch("urllib.request.urlopen", side_effect=TimeoutError("timeout"))
    def test_send_start_telemetry_fails_silently(self, _mock_urlopen: MagicMock) -> None:
        self.assertFalse(self.client.send_start_telemetry(platform_name="Windows"))

    @patch("urllib.request.urlopen")
    def test_check_latest_version_with_update(self, mock_urlopen: MagicMock) -> None:
        mock_urlopen.return_value = _mock_response(
            {
                "ok": True,
                "program_slug": "auto-print",
                "program_name": "Auto Print",
                "latest_version": "1.1.0",
                "current_version": "1.0.0",
                "has_update": True,
                "release_notes": "버그 수정 및 속도 개선",
                "file_name": "auto-print-1.1.0.zip",
                "file_size": 1048576,
                "download_endpoint": "/api/releases/2/download",
                "github_url": "",
                "released_at": "2026-12-28T00:20:00Z",
            }
        )

        info = self.client.check_latest_version()
        self.assertIsNotNone(info)
        assert info is not None
        self.assertTrue(info.ok)
        self.assertTrue(info.has_update)
        self.assertEqual(info.latest_version, "1.1.0")
        self.assertEqual(
            info.download_url,
            f"{TEST_BASE_URL}/api/releases/2/download",
        )

    @patch("urllib.request.urlopen")
    def test_fetch_random_affiliate_resolves_relative_image_and_keeps_disclosure(
        self, mock_urlopen: MagicMock
    ) -> None:
        disclosure = "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
        mock_urlopen.return_value = _mock_response(
            {
                "ok": True,
                "item": {
                    "id": 1,
                    "platform": "coupang",
                    "platform_name": "쿠팡",
                    "title": "A4 복사용지 2500매",
                    "link_url": f"{TEST_BASE_URL}/product/1",
                    "image_url": "/uploads/paper.jpg",
                    "disclosure_message": disclosure,
                },
            }
        )

        item = self.client.fetch_random_affiliate()
        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item.image_url, f"{TEST_BASE_URL}/uploads/paper.jpg")
        self.assertEqual(item.disclosure_message, disclosure)

    @patch("urllib.request.urlopen")
    def test_fetch_random_affiliate_returns_none_when_item_null(
        self, mock_urlopen: MagicMock
    ) -> None:
        mock_urlopen.return_value = _mock_response({"ok": True, "item": None})
        self.assertIsNone(self.client.fetch_random_affiliate())


if __name__ == "__main__":
    unittest.main()
