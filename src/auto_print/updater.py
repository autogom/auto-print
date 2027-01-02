"""크로스플랫폼(Windows / macOS) 자동 업데이트 패키지 추출 및 교체·재시작 모듈."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .api_client import AutogomApiClient, UpdateInfo

ProgressCallback = Callable[[int, int], None]


class UpdateError(RuntimeError):
    """자동 업데이트 준비 또는 적용 중 발생한 오류."""


@dataclass(frozen=True)
class PreparedUpdate:
    version: str
    downloaded_file: Path
    payload_path: Path
    work_dir: Path
    is_macos_bundle: bool


def is_frozen_app() -> bool:
    """PyInstaller로 패키징된 실행파일(.exe / .app) 환경인지 반환합니다."""
    return bool(getattr(sys, "frozen", False))


def get_current_app_target() -> Path | None:
    """현재 실행 중인 앱의 교체 대상 경로(.exe 파일 또는 macOS .app 번들)를 반환합니다."""
    if not is_frozen_app():
        return None

    exe_path = Path(sys.executable).resolve()
    if sys.platform == "darwin":
        for parent in exe_path.parents:
            if parent.suffix.lower() == ".app":
                return parent
        return None
    if sys.platform.startswith("win"):
        return exe_path
    return None


def format_file_size(size_bytes: int) -> str:
    """바이트 크기를 읽기 쉬운 문자열로 변환합니다."""
    if size_bytes <= 0:
        return ""
    units = ["B", "KB", "MB", "GB"]
    value = float(size_bytes)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{size_bytes} B"


def _validate_zip_paths(zip_path: Path, dest_dir: Path) -> None:
    """압축 파일 내 모든 항목이 대상 디렉토리 내부에 머무는지 검증합니다(Zip Slip 방지)."""
    dest_resolved = dest_dir.resolve()
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            for member in zf.infolist():
                member_path = (dest_resolved / member.filename).resolve()
                if member_path != dest_resolved and dest_resolved not in member_path.parents:
                    raise UpdateError(f"안전하지 않은 압축 경로가 포함되어 있습니다: {member.filename}")
    except zipfile.BadZipFile as exc:
        raise UpdateError("다운로드한 업데이트 파일이 올바른 ZIP 형식이 아닙니다.") from exc


def _safe_extract_zip(zip_path: Path, dest_dir: Path) -> None:
    """Zip Slip 경로 이탈을 방지하며 ZIP 압축을 해제합니다."""
    _validate_zip_paths(zip_path, dest_dir)
    dest_resolved = dest_dir.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(dest_resolved)


def _extract_archive(archive_path: Path, dest_dir: Path) -> None:
    """플랫폼에 맞게 ZIP 아카이브를 압축 해제합니다."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    _validate_zip_paths(archive_path, dest_dir)
    if sys.platform == "darwin" and shutil.which("ditto"):
        res = subprocess.run(
            ["ditto", "-x", "-k", str(archive_path), str(dest_dir)],
            capture_output=True,
            text=True,
            check=False,
        )
        if res.returncode == 0:
            return
    _safe_extract_zip(archive_path, dest_dir)


def _find_windows_executable(search_dir: Path) -> Path | None:
    """압축 해제된 폴더에서 AutoPrint Windows 실행파일(.exe)을 찾습니다."""
    candidates = [
        p
        for p in search_dir.rglob("*.exe")
        if p.is_file() and "sumatrapdf" not in p.name.lower()
    ]
    if not candidates:
        return None
    # AutoPrint 이름이 포함된 실행파일 우선, 그다음 상위 경로 우선
    candidates.sort(
        key=lambda p: (
            0 if "autoprint" in p.name.lower() else 1,
            len(p.parts),
            p.name.lower(),
        )
    )
    return candidates[0]


def _find_macos_app_bundle(search_dir: Path) -> Path | None:
    """압축 해제된 폴더에서 macOS .app 번들을 찾습니다."""
    candidates = [
        p
        for p in search_dir.rglob("*.app")
        if p.is_dir() and "__MACOSX" not in p.parts
    ]
    if not candidates:
        return None
    candidates.sort(
        key=lambda p: (
            0 if "autoprint" in p.name.lower() else 1,
            len(p.parts),
            p.name.lower(),
        )
    )
    return candidates[0]


def prepare_update_payload(
    downloaded_file: Path,
    version: str,
    work_dir: Path,
    platform_name: str | None = None,
) -> PreparedUpdate:
    """다운로드한 업데이트 파일(.zip / .exe)을 검증·추출해 교체 대상을 준비합니다."""
    if not downloaded_file.is_file() or downloaded_file.stat().st_size <= 0:
        raise UpdateError("다운로드된 업데이트 파일이 비어 있거나 존재하지 않습니다.")

    plat = (platform_name or ("macOS" if sys.platform == "darwin" else "Windows")).lower()
    suffix = downloaded_file.suffix.lower()

    if plat == "macos":
        if suffix != ".zip":
            raise UpdateError(f"macOS 자동 업데이트는 .zip 패키지(.app 포함)만 지원합니다: {downloaded_file.name}")
        extract_dir = work_dir / "extracted"
        _extract_archive(downloaded_file, extract_dir)
        app_bundle = _find_macos_app_bundle(extract_dir)
        if not app_bundle:
            raise UpdateError("업데이트 패키지에서 macOS 앱(.app)을 찾을 수 없습니다.")
        return PreparedUpdate(
            version=version,
            downloaded_file=downloaded_file,
            payload_path=app_bundle,
            work_dir=work_dir,
            is_macos_bundle=True,
        )

    # Windows
    if suffix == ".exe":
        return PreparedUpdate(
            version=version,
            downloaded_file=downloaded_file,
            payload_path=downloaded_file,
            work_dir=work_dir,
            is_macos_bundle=False,
        )
    if suffix == ".zip":
        extract_dir = work_dir / "extracted"
        _extract_archive(downloaded_file, extract_dir)
        exe_path = _find_windows_executable(extract_dir)
        if not exe_path:
            raise UpdateError("업데이트 패키지에서 Windows 실행파일(.exe)을 찾을 수 없습니다.")
        return PreparedUpdate(
            version=version,
            downloaded_file=downloaded_file,
            payload_path=exe_path,
            work_dir=work_dir,
            is_macos_bundle=False,
        )

    raise UpdateError(f"지원하지 않는 업데이트 파일 형식입니다: {downloaded_file.name}")


def download_and_prepare_update(
    client: AutogomApiClient,
    info: UpdateInfo,
    progress_cb: ProgressCallback | None = None,
    cancel_event=None,
    platform_name: str | None = None,
) -> PreparedUpdate:
    """업데이트 패키지를 임시 폴더로 내려받고 압축 해제·검증합니다."""
    if not info.download_url:
        raise UpdateError("다운로드 URL이 제공되지 않았습니다.")

    work_dir = Path(tempfile.mkdtemp(prefix="autoprint_update_"))
    fallback_name = info.file_name or (
        f"auto-print-{info.latest_version}-macos.zip"
        if (platform_name or "").lower() == "macos" or sys.platform == "darwin"
        else f"auto-print-{info.latest_version}-windows.zip"
    )
    dest_path = work_dir / Path(fallback_name).name

    try:
        saved_path = client.download_file(
            info.download_url,
            dest_path,
            progress_cb=progress_cb,
            cancel_event=cancel_event,
        )
        return prepare_update_payload(
            downloaded_file=saved_path,
            version=info.latest_version,
            work_dir=work_dir,
            platform_name=platform_name,
        )
    except Exception:
        shutil.rmtree(work_dir, ignore_errors=True)
        raise


def resolve_target_install_path(current_target: Path, payload_path: Path) -> Path:
    """현재 설치 경로와 새 페이로드 이름을 기준으로 최종 설치 경로를 계산합니다."""
    # 사용자가 고정 파일명(AutoPrint.exe / AutoPrint.app)을 사용 중이면 바로가기 호환을 위해 같은 이름 유지
    if current_target.name.lower() in ("autoprint.exe", "autoprint.app"):
        return current_target
    return current_target.parent / payload_path.name


def _ps_quote(value: str) -> str:
    """PowerShell 단일 따옴표 문자열로 안전하게 이스케이프합니다."""
    return "'" + value.replace("'", "''") + "'"


def build_windows_update_script(
    pid: int,
    current_exe: Path,
    new_exe: Path,
    target_exe: Path,
    work_dir: Path,
    parent_pid: int | None = None,
) -> str:
    """Windows에서 콘솔 창 없이 앱 종료 대기 후 실행파일을 교체·재실행하는 PowerShell 스크립트를 생성합니다."""
    same_path = current_exe.resolve() == target_exe.resolve()
    backup_exe = target_exe.with_suffix(target_exe.suffix + ".bak")
    wait_pids = [pid]
    if parent_pid and parent_pid != pid:
        wait_pids.append(parent_pid)
    pids_literal = ", ".join(str(p) for p in wait_pids)

    lines = [
        "$ErrorActionPreference = 'Stop'",
        f"$waitPids = @({pids_literal})",
        f"$oldExe = {_ps_quote(str(current_exe))}",
        f"$newExe = {_ps_quote(str(new_exe))}",
        f"$targetExe = {_ps_quote(str(target_exe))}",
        f"$backupExe = {_ps_quote(str(backup_exe))}",
        f"$workDir = {_ps_quote(str(work_dir))}",
        "",
        "# 1) 현재 실행 중인 앱(및 PyInstaller 부트로더) 종료 대기",
        "for ($i = 0; $i -lt 60; $i++) {",
        "    $alive = $false",
        "    foreach ($p in $waitPids) {",
        "        if (Get-Process -Id $p -ErrorAction SilentlyContinue) {",
        "            $alive = $true",
        "            break",
        "        }",
        "    }",
        "    if (-not $alive) { break }",
        "    Start-Sleep -Milliseconds 400",
        "}",
        "Start-Sleep -Milliseconds 500",
        "",
        "# 2) 파일 잠금 해제 재시도와 함께 실행파일 교체",
        "$replaced = $false",
    ]

    if same_path:
        lines.extend(
            [
                "for ($attempt = 0; $attempt -lt 30; $attempt++) {",
                "    try {",
                "        if (Test-Path -LiteralPath $backupExe) { Remove-Item -LiteralPath $backupExe -Force -ErrorAction SilentlyContinue }",
                "        if (Test-Path -LiteralPath $oldExe) { Move-Item -LiteralPath $oldExe -Destination $backupExe -Force }",
                "        Copy-Item -LiteralPath $newExe -Destination $targetExe -Force",
                "        if (Test-Path -LiteralPath $backupExe) { Remove-Item -LiteralPath $backupExe -Force -ErrorAction SilentlyContinue }",
                "        $replaced = $true",
                "        break",
                "    } catch {",
                "        if ((-not (Test-Path -LiteralPath $oldExe)) -and (Test-Path -LiteralPath $backupExe)) {",
                "            Move-Item -LiteralPath $backupExe -Destination $oldExe -Force -ErrorAction SilentlyContinue",
                "        }",
                "        Start-Sleep -Milliseconds 500",
                "    }",
                "}",
            ]
        )
    else:
        lines.extend(
            [
                "for ($attempt = 0; $attempt -lt 30; $attempt++) {",
                "    try {",
                "        Copy-Item -LiteralPath $newExe -Destination $targetExe -Force",
                "        $replaced = $true",
                "        break",
                "    } catch {",
                "        Start-Sleep -Milliseconds 500",
                "    }",
                "}",
                "if ($replaced -and (Test-Path -LiteralPath $oldExe)) {",
                "    for ($delTry = 0; $delTry -lt 10; $delTry++) {",
                "        try {",
                "            Remove-Item -LiteralPath $oldExe -Force",
                "            break",
                "        } catch {",
                "            Start-Sleep -Milliseconds 400",
                "        }",
                "    }",
                "}",
            ]
        )

    lines.extend(
        [
            "if (-not $replaced) { exit 1 }",
            "",
            "# 3) 새 버전 실행 후 임시 폴더 정리",
            "$targetDir = Split-Path -Parent $targetExe",
            "Start-Process -FilePath $targetExe -WorkingDirectory $targetDir",
            "Start-Sleep -Seconds 2",
            "Remove-Item -LiteralPath $workDir -Recurse -Force -ErrorAction SilentlyContinue",
            "exit 0",
            "",
        ]
    )
    return "\r\n".join(lines)


def build_macos_update_script(
    pid: int,
    current_app: Path,
    new_app: Path,
    target_app: Path,
    work_dir: Path,
) -> str:
    """macOS에서 앱 종료 대기 후 .app 번들을 교체하고 재실행하는 셸 스크립트를 생성합니다."""
    import shlex

    same_path = current_app.resolve() == target_app.resolve()
    backup_app = target_app.parent / f"{target_app.name}.bak"

    lines = [
        "#!/bin/bash",
        "set -u",
        f"PID={pid}",
        f"OLD_APP={shlex.quote(str(current_app))}",
        f"NEW_APP={shlex.quote(str(new_app))}",
        f"TARGET_APP={shlex.quote(str(target_app))}",
        f"BACKUP_APP={shlex.quote(str(backup_app))}",
        f"WORK_DIR={shlex.quote(str(work_dir))}",
        "",
        "TRIES=0",
        'while kill -0 "$PID" 2>/dev/null; do',
        "  TRIES=$((TRIES + 1))",
        '  if [ "$TRIES" -ge 60 ]; then break; fi',
        "  sleep 0.5",
        "done",
        "sleep 0.5",
        "",
    ]

    if same_path:
        lines.extend(
            [
                'rm -rf "$BACKUP_APP"',
                'if [ -d "$OLD_APP" ]; then mv "$OLD_APP" "$BACKUP_APP" || exit 1; fi',
                'if ditto "$NEW_APP" "$TARGET_APP" 2>/dev/null || mv "$NEW_APP" "$TARGET_APP"; then',
                '  rm -rf "$BACKUP_APP"',
                "else",
                '  if [ -d "$BACKUP_APP" ]; then mv "$BACKUP_APP" "$OLD_APP"; fi',
                "  exit 1",
                "fi",
            ]
        )
    else:
        lines.extend(
            [
                'rm -rf "$TARGET_APP"',
                'if ditto "$NEW_APP" "$TARGET_APP" 2>/dev/null || mv "$NEW_APP" "$TARGET_APP"; then',
                '  rm -rf "$OLD_APP"',
                "else",
                "  exit 1",
                "fi",
            ]
        )

    lines.extend(
        [
            'xattr -dr com.apple.quarantine "$TARGET_APP" 2>/dev/null || true',
            'open -n "$TARGET_APP"',
            "sleep 1",
            'rm -rf "$WORK_DIR"',
            "",
        ]
    )
    return "\n".join(lines)


def launch_updater(prepared: PreparedUpdate, current_target: Path | None = None) -> Path:
    """교체 스크립트를 생성하고 백그라운드 프로세스로 실행합니다. 최종 설치 경로를 반환합니다."""
    target = current_target or get_current_app_target()
    if target is None:
        raise UpdateError("패키징된 실행파일(.exe / .app) 환경에서만 자동 교체를 실행할 수 있습니다.")

    final_target = resolve_target_install_path(target, prepared.payload_path)
    pid = os.getpid()

    if sys.platform.startswith("win"):
        script_path = prepared.work_dir / "apply_update.ps1"
        # PyInstaller --onefile 실행 시 부모 부트로더 프로세스도 함께 종료 대기
        parent_pid = os.getppid() if is_frozen_app() else None
        script_content = build_windows_update_script(
            pid=pid,
            current_exe=target,
            new_exe=prepared.payload_path,
            target_exe=final_target,
            work_dir=prepared.work_dir,
            parent_pid=parent_pid,
        )
        # Windows PowerShell 5.1 한글 경로 호환을 위해 UTF-8 BOM으로 저장
        script_path.write_text(script_content, encoding="utf-8-sig")
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
        subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-WindowStyle",
                "Hidden",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script_path),
            ],
            cwd=str(prepared.work_dir),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creationflags,
            close_fds=True,
        )
        return final_target

    if sys.platform == "darwin":
        script_path = prepared.work_dir / "apply_update.sh"
        script_content = build_macos_update_script(
            pid=pid,
            current_app=target,
            new_app=prepared.payload_path,
            target_app=final_target,
            work_dir=prepared.work_dir,
        )
        script_path.write_text(script_content, encoding="utf-8")
        script_path.chmod(0o700)
        subprocess.Popen(
            ["/bin/bash", str(script_path)],
            cwd=str(prepared.work_dir),
            start_new_session=True,
            close_fds=True,
        )
        return final_target

    raise UpdateError("현재 운영체제에서는 자동 파일 교체를 지원하지 않습니다.")
