"""다중 폴더 감시(이벤트 + 주기 폴링 하이브리드) 및 순차 PDF 자동 인쇄 워커 모듈."""

from __future__ import annotations

import queue
import threading
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from .config import DEFAULT_STABILITY_SECONDS, PDF_EXTENSIONS
from .file_ops import (
    has_filename_prefix,
    is_supported_file,
    rename_with_prefix,
    scan_unprinted_files,
    wait_until_file_ready,
)
from .printer import PrintOptions, print_file, print_pdf


@dataclass(frozen=True)
class WatchConfig:
    folders: tuple[Path, ...]
    prefix: str
    existing_file_mode: str  # "new_only" | "include_existing"
    print_options: PrintOptions
    allowed_extensions: tuple[str, ...] = PDF_EXTENSIONS
    stability_seconds: float = DEFAULT_STABILITY_SECONDS
    poll_interval_seconds: float = 1.5


LogCallback = Callable[[str, str], None]  # (level: info|success|warning|error, message)
StatsCallback = Callable[[int, int, int], None]  # (printed_delta, pending_count, failed_delta)
FileSignature = tuple[int, int]  # (st_mtime_ns, st_size)


def _normalize_path_key(path: Path) -> str:
    """OS·한글 NFD/NFC 차이를 흡수해 경로 비교용 고유 키를 반환합니다."""
    return unicodedata.normalize("NFC", str(path.resolve()))


def _file_signature(path: Path) -> FileSignature | None:
    """파일의 (수정 시각 ns, 크기 bytes) 시그니처를 반환합니다."""
    try:
        st = path.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


class _PdfEventHandler(FileSystemEventHandler):
    """감시 폴더 내 새 PDF 생성/이동/수정 및 삭제 이벤트를 전달합니다."""

    def __init__(
        self,
        target_folder: Path,
        enqueue_fn: Callable[[Path], None],
        delete_fn: Callable[[Path], None],
    ) -> None:
        super().__init__()
        self._target_key = _normalize_path_key(target_folder)
        self._enqueue = enqueue_fn
        self._on_delete = delete_fn

    def _is_direct_child(self, path: Path) -> bool:
        try:
            return _normalize_path_key(path.parent) == self._target_key
        except OSError:
            return False

    def _handle_path(self, raw_path: str) -> None:
        path = Path(raw_path)
        if self._is_direct_child(path):
            self._enqueue(path)

    def on_created(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._handle_path(str(event.src_path))

    def on_moved(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        src = Path(str(event.src_path))
        if self._is_direct_child(src):
            self._on_delete(src)
        if hasattr(event, "dest_path"):
            self._handle_path(str(event.dest_path))

    def on_modified(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            self._handle_path(str(event.src_path))

    def on_deleted(self, event: FileSystemEvent) -> None:
        if not event.is_directory:
            path = Path(str(event.src_path))
            if self._is_direct_child(path):
                self._on_delete(path)


class AutoPrintWatcher:
    """여러 지정 폴더를 동시에 감시하고 새 PDF를 안정화 대기 후 인쇄·말머리 변경하는 서비스."""

    def __init__(
        self,
        config: WatchConfig,
        on_log: LogCallback,
        on_stats: StatsCallback,
    ) -> None:
        self._config = config
        self._on_log = on_log
        self._on_stats = on_stats

        self._queue: queue.Queue[Path] = queue.Queue()
        self._state_lock = threading.Lock()
        self._in_flight: set[str] = set()
        # (경로 -> (mtime_ns, size)) 스냅샷: 덮어쓰기·삭제 후 재생성된 동일 이름 파일도 새 파일로 인식
        self._ignored_existing: dict[str, FileSignature] = {}
        self._failed_signatures: dict[str, FileSignature] = {}
        self._watched_folders: list[Path] = []

        self._stop_event = threading.Event()
        self._observer: Observer | None = None
        self._worker_thread: threading.Thread | None = None
        self._poll_thread: threading.Thread | None = None
        self._running = False

    @property
    def is_running(self) -> bool:
        return self._running

    def _forget_path(self, path: Path) -> None:
        """삭제되거나 이동된 파일은 기존 무시 스냅샷/실패 기록에서 즉시 제거합니다."""
        try:
            key = _normalize_path_key(path)
        except OSError:
            return
        with self._state_lock:
            self._ignored_existing.pop(key, None)
            self._failed_signatures.pop(key, None)

    def _enqueue(self, path: Path) -> None:
        if self._stop_event.is_set():
            return
        if not is_supported_file(path, self._config.allowed_extensions):
            return
        # 재귀 루프 방지: 이미 지정 말머리로 시작하는 파일은 무시
        if has_filename_prefix(path, self._config.prefix):
            return

        try:
            resolved = path.resolve()
            key = _normalize_path_key(resolved)
        except OSError:
            return

        current_sig = _file_signature(resolved)
        if current_sig is None:
            return

        with self._state_lock:
            ignored_sig = self._ignored_existing.get(key)
            if ignored_sig is not None:
                if current_sig == ignored_sig:
                    return
                # 같은 이름이지만 크기나 수정 시각이 바뀌었으면 덮어쓰기/신규 파일로 간주
                self._ignored_existing.pop(key, None)

            failed_sig = self._failed_signatures.get(key)
            if failed_sig is not None:
                if current_sig == failed_sig:
                    return
                self._failed_signatures.pop(key, None)

            if key in self._in_flight:
                return
            self._in_flight.add(key)
            pending = len(self._in_flight)

        self._queue.put(resolved)
        self._on_stats(0, pending, 0)
        self._on_log("info", f"새 파일 감지: [{resolved.parent.name}] {resolved.name} (복사 완료 대기 중)")

    def start(self) -> None:
        if self._running:
            return

        unique_folders: list[Path] = []
        seen: set[str] = set()
        for folder in self._config.folders:
            if not folder.is_dir():
                raise FileNotFoundError(f"감시 폴더를 찾을 수 없습니다: {folder}")
            resolved = folder.resolve()
            key = _normalize_path_key(resolved)
            if key not in seen:
                seen.add(key)
                unique_folders.append(resolved)

        if not unique_folders:
            raise ValueError("감시할 폴더가 하나 이상 필요합니다.")

        self._watched_folders = unique_folders
        self._stop_event.clear()

        with self._state_lock:
            self._in_flight.clear()
            self._ignored_existing.clear()
            self._failed_signatures.clear()
            if self._config.existing_file_mode == "new_only":
                for folder in unique_folders:
                    for existing_file in scan_unprinted_files(
                        folder, self._config.prefix, self._config.allowed_extensions
                    ):
                        sig = _file_signature(existing_file)
                        if sig is not None:
                            self._ignored_existing[_normalize_path_key(existing_file)] = sig

        self._running = True

        self._worker_thread = threading.Thread(
            target=self._worker_loop,
            name="AutoPrintWorker",
            daemon=True,
        )
        self._worker_thread.start()

        # OS 이벤트 감시(FSEvents / ReadDirectoryChangesW) — 권한/환경 제약으로 실패해도 폴링 스레드가 계속 감시
        try:
            observer = Observer()
            for folder in unique_folders:
                handler = _PdfEventHandler(folder, self._enqueue, self._forget_path)
                observer.schedule(handler, str(folder), recursive=False)
            observer.start()
            self._observer = observer
        except Exception as exc:
            self._observer = None
            self._on_log("warning", f"OS 실시간 이벤트 감시 초기화 건너뜀 (주기 폴링 모드로 동작): {exc}")

        # 클라우드 동기화 폴더·네트워크 드라이브·FSEvents 누락 대비 보조 폴링 스레드
        self._poll_thread = threading.Thread(
            target=self._poll_loop,
            name="AutoPrintPoller",
            daemon=True,
        )
        self._poll_thread.start()

        self._on_log("info", f"다중 폴더 감시 시작 ({len(unique_folders)}개 폴더):")
        for folder in unique_folders:
            self._on_log("info", f"  - {folder}")

        if self._config.existing_file_mode == "include_existing":
            total_existing: list[Path] = []
            for folder in unique_folders:
                total_existing.extend(
                    scan_unprinted_files(folder, self._config.prefix, self._config.allowed_extensions)
                )
            total_existing.sort(key=lambda p: p.stat().st_mtime)
            if total_existing:
                self._on_log(
                    "info",
                    f"기존 미출력 파일 {len(total_existing)}건을 대기열에 추가합니다.",
                )
                for item in total_existing:
                    self._enqueue(item)
            else:
                self._on_log("info", "기존 미출력 파일이 없습니다. 새 파일을 기다립니다.")
        else:
            ignored_cnt = len(self._ignored_existing)
            self._on_log(
                "info",
                f"신규 파일 전용 모드: 기존 미출력 파일 {ignored_cnt}건은 건너뛰고 새로 추가·교체되는 파일만 자동 출력합니다.",
            )

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        self._stop_event.set()

        if self._observer is not None:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._observer = None

        if self._poll_thread is not None:
            self._poll_thread.join(timeout=5)
            self._poll_thread = None

        if self._worker_thread is not None:
            self._worker_thread.join(timeout=5)
            self._worker_thread = None

        with self._state_lock:
            self._in_flight.clear()
            self._ignored_existing.clear()
            self._failed_signatures.clear()
        self._on_stats(0, 0, 0)
        self._on_log("info", "폴더 감시를 중지했습니다.")

    def _poll_loop(self) -> None:
        """OS 파일 이벤트가 누락되는 환경에서도 새 PDF와 삭제·덮어쓰기를 정확히 반영합니다."""
        interval = max(0.5, float(self._config.poll_interval_seconds))
        while not self._stop_event.wait(interval):
            live_keys: set[str] = set()
            for folder in self._watched_folders:
                if self._stop_event.is_set():
                    return
                try:
                    candidates = scan_unprinted_files(
                        folder, self._config.prefix, self._config.allowed_extensions
                    )
                except OSError:
                    continue
                for pdf in candidates:
                    try:
                        live_keys.add(_normalize_path_key(pdf))
                    except OSError:
                        continue
                    self._enqueue(pdf)

            # 삭제된 파일은 기존 무시/실패 스냅샷에서 제거하여 추후 동일 이름 재추가 시 정상 감지
            with self._state_lock:
                for stale_key in list(self._ignored_existing.keys()):
                    if stale_key not in live_keys:
                        self._ignored_existing.pop(stale_key, None)
                for stale_key in list(self._failed_signatures.keys()):
                    if stale_key not in live_keys:
                        self._failed_signatures.pop(stale_key, None)

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                pdf_path = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue

            key = _normalize_path_key(pdf_path)
            printed_delta = 0
            failed_delta = 0
            try:
                printed_delta, failed_delta = self._process_file(pdf_path)
            except Exception as exc:  # pragma: no cover - 방어적 처리
                failed_delta = 1
                self._on_log("error", f"처리 중 예기치 않은 오류 ({pdf_path.name}): {exc}")
            finally:
                fail_sig = _file_signature(pdf_path) if failed_delta > 0 else None
                with self._state_lock:
                    self._in_flight.discard(key)
                    if failed_delta > 0 and fail_sig is not None:
                        self._failed_signatures[key] = fail_sig
                    pending = len(self._in_flight)
                self._on_stats(printed_delta, pending, failed_delta)
                self._queue.task_done()

    def _process_file(self, pdf_path: Path) -> tuple[int, int]:
        # 복사/다운로드 완료 안정화 대기
        ready = wait_until_file_ready(
            pdf_path,
            stability_seconds=self._config.stability_seconds,
            stop_event=self._stop_event,
        )
        if self._stop_event.is_set():
            return 0, 0
        if not ready:
            self._on_log("warning", f"파일 준비 시간 초과 또는 삭제됨: {pdf_path.name}")
            return 0, 1

        # 대기 중 이름이 바뀌었거나 말머리가 붙었는지 재확인
        if not pdf_path.is_file() or has_filename_prefix(pdf_path, self._config.prefix):
            return 0, 0

        self._on_log(
            "info",
            f"인쇄 요청 중: [{pdf_path.parent.name}] {pdf_path.name} → {self._config.print_options.printer_name or '기본 프린터'}",
        )
        if pdf_path.suffix.lower() == ".pdf":
            result = print_pdf(pdf_path, self._config.print_options)
        else:
            result = print_file(pdf_path, self._config.print_options)
        if not result.success:
            self._on_log("error", f"{pdf_path.name} — {result.message}")
            return 0, 1

        # 인쇄 스풀러 전달 완료 → 말머리 변경
        try:
            renamed = rename_with_prefix(pdf_path, self._config.prefix)
            self._on_log(
                "success",
                f"출력 완료 및 이름 변경: [{pdf_path.parent.name}] {pdf_path.name} → {renamed.name}",
            )
        except OSError as exc:
            self._on_log(
                "warning",
                f"인쇄는 요청되었으나 파일명 변경 실패 ({pdf_path.name}): {exc}",
            )
        return 1, 0
