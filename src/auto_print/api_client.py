"""오토곰 공개 API 클라이언트 (익명 실행 통계, 최신 버전 확인, 어필리에이트 배너)."""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from .config import (
    API_BASE_URL,
    API_TIMEOUT_SECONDS,
    APP_VERSION,
    PROGRAM_SLUG,
    get_platform_name,
)

USER_AGENT = f"AutoPrint/{APP_VERSION} ({get_platform_name()})"


@dataclass(frozen=True)
class UpdateInfo:
    ok: bool
    program_slug: str
    program_name: str
    latest_version: str
    current_version: str
    has_update: bool
    release_notes: str
    file_name: str
    file_size: int
    download_url: str
    github_url: str
    released_at: str


@dataclass(frozen=True)
class AffiliateItem:
    id: int
    platform: str
    platform_name: str
    title: str
    link_url: str
    image_url: str
    disclosure_message: str


def resolve_api_url(path_or_url: str, base_url: str = API_BASE_URL) -> str:
    """상대 경로(`/...`)를 API 기본 URL과 결합하여 절대 URL로 반환합니다."""
    if not path_or_url:
        return ""
    if path_or_url.startswith(("http://", "https://")):
        return path_or_url
    base = base_url.rstrip("/")
    if path_or_url.startswith("/"):
        return f"{base}{path_or_url}"
    return f"{base}/{path_or_url}"


class AutogomApiClient:
    """오토곰 공개 API 비동기/백그라운드 호출용 클라이언트."""

    def __init__(
        self,
        base_url: str = API_BASE_URL,
        program_slug: str = PROGRAM_SLUG,
        app_version: str = APP_VERSION,
        timeout: float = API_TIMEOUT_SECONDS,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.program_slug = program_slug
        self.app_version = app_version
        self.timeout = timeout

    def _request_json(
        self,
        method: str,
        url: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        data = None
        headers = {
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        }
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                if resp.status < 200 or resp.status >= 300:
                    return None
                body = resp.read().decode("utf-8")
                parsed = json.loads(body)
                return parsed if isinstance(parsed, dict) else None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            return None

    def send_start_telemetry(self, platform_name: str | None = None) -> bool:
        """프로그램 시작 익명 통계를 전송합니다. 개인정보는 전송하지 않으며 실패해도 무시합니다."""
        url = f"{self.base_url}/api/telemetry/start"
        payload = {
            "program_slug": self.program_slug,
            "version": self.app_version,
            "platform": platform_name or get_platform_name(),
        }
        result = self._request_json("POST", url, payload=payload)
        return result is not None

    def check_latest_version(self, platform_name: str | None = None) -> UpdateInfo | None:
        """최신 버전 정보를 조회합니다. 오프라인/오류 시 None을 반환합니다."""
        slug_quoted = urllib.parse.quote(self.program_slug, safe="")
        target_platform = (platform_name or get_platform_name()).strip().lower()
        query = urllib.parse.urlencode(
            {
                "current_version": self.app_version,
                "platform": target_platform,
            }
        )
        url = f"{self.base_url}/api/programs/{slug_quoted}/latest?{query}"
        data = self._request_json("GET", url)
        if not data:
            return None

        ok = bool(data.get("ok", False))
        file_name = str(data.get("file_name") or "")
        download_endpoint = str(data.get("download_endpoint") or "")
        raw_file_size = data.get("file_size")

        # 서버가 OS별 artifacts 배열을 내려주면 현재 실행 OS에 맞는 아티팩트를 우선 선택
        artifacts = data.get("artifacts")
        if isinstance(artifacts, list):
            for artifact in artifacts:
                if not isinstance(artifact, dict):
                    continue
                art_platform = str(artifact.get("platform") or "").strip().lower()
                if art_platform == target_platform:
                    art_ep = str(artifact.get("download_endpoint") or "").strip()
                    if art_ep:
                        download_endpoint = art_ep
                    art_name = str(artifact.get("file_name") or "").strip()
                    if art_name:
                        file_name = art_name
                    if artifact.get("file_size") is not None:
                        raw_file_size = artifact.get("file_size")
                    break

        download_url = resolve_api_url(download_endpoint, self.base_url)

        try:
            file_size = int(raw_file_size or 0)
        except (TypeError, ValueError):
            file_size = 0

        return UpdateInfo(
            ok=ok,
            program_slug=str(data.get("program_slug") or self.program_slug),
            program_name=str(data.get("program_name") or ""),
            latest_version=str(data.get("latest_version") or ""),
            current_version=str(data.get("current_version") or self.app_version),
            has_update=bool(data.get("has_update", False)),
            release_notes=str(data.get("release_notes") or ""),
            file_name=file_name,
            file_size=file_size,
            download_url=download_url,
            github_url=str(data.get("github_url") or ""),
            released_at=str(data.get("released_at") or ""),
        )

    def fetch_random_affiliate(self, platform: str | None = None) -> AffiliateItem | None:
        """어필리에이트 추천 배너 1건을 조회합니다. item이 없거나 오류 시 None을 반환합니다."""
        url = f"{self.base_url}/api/affiliates/random"
        if platform:
            url = f"{url}?{urllib.parse.urlencode({'platform': platform})}"

        data = self._request_json("GET", url)
        if not data or not data.get("ok"):
            return None

        item = data.get("item")
        if not isinstance(item, dict):
            return None

        title = str(item.get("title") or "").strip()
        link_url = str(item.get("link_url") or "").strip()
        if not title or not link_url:
            return None

        raw_image = str(item.get("image_url") or "").strip()
        image_url = resolve_api_url(raw_image, self.base_url) if raw_image else ""

        try:
            item_id = int(item.get("id") or 0)
        except (TypeError, ValueError):
            item_id = 0

        return AffiliateItem(
            id=item_id,
            platform=str(item.get("platform") or ""),
            platform_name=str(item.get("platform_name") or ""),
            title=title,
            link_url=link_url,
            image_url=image_url,
            disclosure_message=str(item.get("disclosure_message") or ""),
        )

    def fetch_image_bytes(self, image_url: str) -> bytes | None:
        """배너 썸네일 이미지를 바이트로 내려받습니다. 실패 시 None을 반환합니다."""
        if not image_url:
            return None
        resolved = resolve_api_url(image_url, self.base_url)
        req = urllib.request.Request(
            resolved,
            headers={"User-Agent": USER_AGENT},
            method="GET",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                if resp.status < 200 or resp.status >= 300:
                    return None
                return resp.read()
        except (urllib.error.URLError, TimeoutError, OSError):
            return None

    def download_file(
        self,
        url: str,
        dest_path,
        progress_cb=None,
        cancel_event=None,
        timeout: float = 30.0,
        chunk_size: int = 65536,
    ):
        """업데이트 패키지 등 대용량 파일을 스트리밍으로 내려받습니다."""
        from pathlib import Path
        import re

        resolved = resolve_api_url(url, self.base_url)
        if not resolved:
            raise ValueError("다운로드 URL이 비어 있습니다.")

        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)

        req = urllib.request.Request(
            resolved,
            headers={"User-Agent": USER_AGENT},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status < 200 or resp.status >= 300:
                raise RuntimeError(f"다운로드 실패 (HTTP {resp.status})")

            # 서버가 Content-Disposition으로 파일명을 내려주고 dest에 확장자가 없다면 보완
            content_disp = resp.headers.get("Content-Disposition") or ""
            if not dest.suffix and content_disp:
                m_fname = re.search(r'filename="?([^";]+)"?', content_disp)
                if m_fname:
                    dest = dest.parent / Path(m_fname.group(1)).name

            total_header = resp.headers.get("Content-Length")
            try:
                total_bytes = int(total_header) if total_header else 0
            except ValueError:
                total_bytes = 0

            downloaded = 0
            with dest.open("wb") as fh:
                while True:
                    if cancel_event is not None and cancel_event.is_set():
                        raise InterruptedError("사용자가 다운로드를 취소했습니다.")
                    chunk = resp.read(chunk_size)
                    if not chunk:
                        break
                    fh.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb is not None:
                        progress_cb(downloaded, total_bytes)

            if downloaded <= 0:
                raise RuntimeError("다운로드된 파일이 비어 있습니다.")
            if total_bytes > 0 and downloaded < total_bytes:
                raise RuntimeError("다운로드가 완전히 끝나지 않았습니다.")

        return dest
