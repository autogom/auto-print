"""UI 블로킹 방지를 위한 백그라운드 QThread 워커 모음."""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from ..api_client import AffiliateItem, AutogomApiClient, UpdateInfo
from ..printer import PrintOptions, list_printers, print_file
from ..updater import PreparedUpdate, download_and_prepare_update


class TelemetryWorker(QThread):
    """최초 설치 시 익명 사용자 카운트를 1회 백그라운드 전송합니다."""

    sent = Signal(bool)

    def __init__(self, client: AutogomApiClient, parent=None) -> None:
        super().__init__(parent)
        self._client = client

    def run(self) -> None:
        ok = self._client.send_start_telemetry()
        self.sent.emit(ok)


class UpdateCheckWorker(QThread):
    """최신 버전 확인을 백그라운드에서 수행합니다."""

    finished_check = Signal(object, bool)  # (UpdateInfo | None, is_manual)

    def __init__(self, client: AutogomApiClient, is_manual: bool = False, parent=None) -> None:
        super().__init__(parent)
        self._client = client
        self._is_manual = is_manual

    def run(self) -> None:
        info: UpdateInfo | None = self._client.check_latest_version()
        self.finished_check.emit(info, self._is_manual)


class AffiliateWorker(QThread):
    """어필리에이트 배너 정보와 썸네일 이미지를 백그라운드에서 불러옵니다."""

    loaded = Signal(object, object)  # (AffiliateItem | None, bytes | None)

    def __init__(self, client: AutogomApiClient, parent=None) -> None:
        super().__init__(parent)
        self._client = client

    def run(self) -> None:
        item: AffiliateItem | None = self._client.fetch_random_affiliate()
        image_bytes: bytes | None = None
        if item and item.image_url:
            image_bytes = self._client.fetch_image_bytes(item.image_url)
        self.loaded.emit(item, image_bytes)


class PrinterListWorker(QThread):
    """OS에 설치된 프린터 목록을 백그라운드에서 조회합니다."""

    loaded = Signal(list, str)  # (printer_names, default_printer)

    def run(self) -> None:
        printers, default_printer = list_printers()
        self.loaded.emit(printers, default_printer)


class ImmediatePrintWorker(QThread):
    """사용자가 직접 선택한 PDF 파일들을 백그라운드에서 즉시 순차 인쇄합니다."""

    log_emitted = Signal(str, str)  # (level, message)
    stats_emitted = Signal(int, int, int)  # (printed_delta, pending_delta_or_count, failed_delta)
    completed = Signal(int, int)  # (success_count, fail_count)

    def __init__(
        self,
        pdf_paths: list[Path],
        print_options: PrintOptions,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._pdf_paths = pdf_paths
        self._print_options = print_options

    def run(self) -> None:
        total = len(self._pdf_paths)
        success_count = 0
        fail_count = 0
        printer_label = self._print_options.printer_name or "기본 프린터"

        self.log_emitted.emit("info", f"선택한 파일 {total}건 즉시 출력을 시작합니다. (프린터: {printer_label})")

        for idx, file_path in enumerate(self._pdf_paths, start=1):
            remaining_after = total - idx
            self.log_emitted.emit("info", f"[즉시 출력 {idx}/{total}] 인쇄 요청: {file_path.name}")
            result = print_file(file_path, self._print_options)
            if result.success:
                success_count += 1
                self.log_emitted.emit("success", f"[즉시 출력 완료] {pdf_path.name}")
                self.stats_emitted.emit(1, remaining_after, 0)
            else:
                fail_count += 1
                self.log_emitted.emit("error", f"[즉시 출력 실패] {pdf_path.name} — {result.message}")
                self.stats_emitted.emit(0, remaining_after, 1)

        self.completed.emit(success_count, fail_count)


class UpdateDownloadWorker(QThread):
    """최신 업데이트 패키지를 백그라운드에서 다운로드·추출합니다."""

    progress_changed = Signal(int, int)  # (downloaded_bytes, total_bytes)
    completed = Signal(object)  # PreparedUpdate
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, client: AutogomApiClient, info: UpdateInfo, parent=None) -> None:
        super().__init__(parent)
        self._client = client
        self._info = info
        self._cancel_event = threading.Event()

    def request_cancel(self) -> None:
        self._cancel_event.set()

    def run(self) -> None:
        try:
            prepared: PreparedUpdate = download_and_prepare_update(
                self._client,
                self._info,
                progress_cb=lambda downloaded, total: self.progress_changed.emit(downloaded, total),
                cancel_event=self._cancel_event,
            )
            self.completed.emit(prepared)
        except InterruptedError:
            self.cancelled.emit()
        except Exception as exc:
            self.failed.emit(str(exc))
