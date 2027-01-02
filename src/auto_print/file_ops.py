"""PDF 파일 필터링, 복사 완료 안정화 대기, 말머리 변경 및 충돌 방지 유틸리티."""

from __future__ import annotations

import threading
import time
import unicodedata
from pathlib import Path

TEMP_FILE_PREFIXES = (".", "~$")


def is_supported_file(path: Path, allowed_extensions: tuple[str, ...] = (".pdf",)) -> bool:
    """허용된 확장자의 일반 파일인지 판별합니다. 숨김 파일이나 임시 파일은 제외합니다."""
    name = path.name
    if not name:
        return False
    if any(name.startswith(prefix) for prefix in TEMP_FILE_PREFIXES):
        return False
    normalized_exts = {ext.lower() for ext in allowed_extensions}
    return path.suffix.lower() in normalized_exts


def is_pdf_file(path: Path) -> bool:
    """일반 PDF 파일인지 판별합니다. 숨김 파일이나 임시 파일은 제외합니다."""
    return is_supported_file(path, (".pdf",))


def has_filename_prefix(path: Path, prefix: str) -> bool:
    """파일명이 지정한 말머리로 시작하는지 확인합니다 (macOS 한글 NFD/NFC 정규화 포함)."""
    if not prefix:
        return False
    norm_name = unicodedata.normalize("NFC", path.name)
    norm_prefix = unicodedata.normalize("NFC", prefix)
    return norm_name.startswith(norm_prefix)


def is_file_readable(path: Path) -> bool:
    """파일 잠금이 풀려 읽기 가능하고 비어있지 않은지 확인합니다."""
    try:
        if not path.is_file():
            return False
        if path.stat().st_size <= 0:
            return False
        with path.open("rb") as fh:
            header = fh.read(4)
            return len(header) > 0
    except OSError:
        return False


def is_file_readable_pdf(path: Path) -> bool:
    """하위 호환용 별칭: 파일 잠금이 풀려 읽기 가능하고 비어있지 않은지 확인합니다."""
    return is_file_readable(path)


def wait_until_file_ready(
    path: Path,
    stability_seconds: float = 1.5,
    poll_interval: float = 0.4,
    max_wait_seconds: float = 120.0,
    stop_event: threading.Event | None = None,
) -> bool:
    """파일 복사/다운로드가 완료되어 크기가 안정화되고 읽기 가능할 때까지 대기합니다."""
    start = time.monotonic()
    last_size: int | None = None
    stable_since: float | None = None

    while True:
        if stop_event and stop_event.is_set():
            return False

        now = time.monotonic()
        if now - start > max_wait_seconds:
            return False

        try:
            if not path.is_file():
                last_size = None
                stable_since = None
            else:
                current_size = path.stat().st_size
                if current_size > 0 and current_size == last_size:
                    if stable_since is None:
                        stable_since = now
                    if (now - stable_since) >= stability_seconds and is_file_readable_pdf(path):
                        return True
                else:
                    last_size = current_size
                    stable_since = now if current_size > 0 else None
        except OSError:
            last_size = None
            stable_since = None

        if stop_event:
            if stop_event.wait(poll_interval):
                return False
        else:
            time.sleep(poll_interval)


def build_prefixed_path(path: Path, prefix: str) -> Path:
    """말머리를 붙인 대상 경로를 계산하며, 동일 파일명이 이미 있으면 (1), (2)... 번호를 붙입니다."""
    if not prefix:
        return path

    parent = path.parent
    stem = path.stem
    suffix = path.suffix

    candidate = parent / f"{prefix}{stem}{suffix}"
    if not candidate.exists():
        return candidate

    counter = 1
    while True:
        numbered = parent / f"{prefix}{stem} ({counter}){suffix}"
        if not numbered.exists():
            return numbered
        counter += 1


def rename_with_prefix(path: Path, prefix: str, retries: int = 5, retry_delay: float = 0.4) -> Path:
    """출력 완료 후 파일명 앞에 말머리를 붙입니다. 잠금 오류 시 짧게 재시도합니다."""
    if not prefix or has_filename_prefix(path, prefix):
        return path

    last_error: OSError | None = None
    for attempt in range(retries):
        target = build_prefixed_path(path, prefix)
        try:
            path.rename(target)
            return target
        except FileExistsError:
            # 드물게 동시 충돌이 발생한 경우 다음 번호로 재시도
            continue
        except OSError as exc:
            last_error = exc
            if attempt < retries - 1:
                time.sleep(retry_delay)

    if last_error:
        raise last_error
    return path


from dataclasses import dataclass


@dataclass(frozen=True)
class BatchRenameResult:
    renamed: list[tuple[Path, Path]]
    failed: list[tuple[Path, str]]


def scan_unprinted_files(
    folder: Path,
    prefix: str,
    allowed_extensions: tuple[str, ...] = (".pdf",),
) -> list[Path]:
    """폴더 내 허용 확장자 파일 중 지정 말머리가 없는 목록을 수정 시간순으로 반환합니다."""
    if not folder.is_dir():
        return []

    matched: list[Path] = []
    for entry in folder.iterdir():
        if not entry.is_file():
            continue
        if not is_supported_file(entry, allowed_extensions):
            continue
        if has_filename_prefix(entry, prefix):
            continue
        matched.append(entry)

    matched.sort(key=lambda p: p.stat().st_mtime)
    return matched


def scan_unprinted_pdfs(folder: Path, prefix: str) -> list[Path]:
    """하위 호환용: 폴더 내 기존 PDF 중 지정 말머리가 없는 파일 목록을 반환합니다."""
    return scan_unprinted_files(folder, prefix, (".pdf",))


def batch_rename_with_prefix(
    folders: list[Path],
    prefix: str,
    allowed_extensions: tuple[str, ...] = (".pdf",),
) -> BatchRenameResult:
    """등록된 여러 폴더의 미출력 대상 파일에 지정 말머리를 일괄 적용합니다."""
    renamed: list[tuple[Path, Path]] = []
    failed: list[tuple[Path, str]] = []

    if not prefix:
        return BatchRenameResult(renamed=renamed, failed=failed)

    seen_folders: set[Path] = set()
    for folder in folders:
        if not folder.is_dir():
            continue
        resolved_folder = folder.resolve()
        if resolved_folder in seen_folders:
            continue
        seen_folders.add(resolved_folder)

        for target_file in scan_unprinted_files(resolved_folder, prefix, allowed_extensions):
            try:
                new_path = rename_with_prefix(target_file, prefix)
                renamed.append((target_file, new_path))
            except OSError as exc:
                failed.append((target_file, str(exc)))

    return BatchRenameResult(renamed=renamed, failed=failed)
