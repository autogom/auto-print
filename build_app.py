"""PyInstaller 크로스플랫폼(macOS / Windows) 버전 포함 실행파일 및 배포 ZIP 빌드 스크립트."""

from __future__ import annotations

import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from auto_print.config import APP_VERSION, PROGRAM_SLUG  # noqa: E402

BUILD_NAME = f"AutoPrint-{APP_VERSION}"


def _package_release_zip(is_win: bool) -> Path | None:
    dist_dir = ROOT / "dist"
    license_file = ROOT / "THIRD_PARTY_LICENSES.md"

    if is_win:
        exe_path = dist_dir / f"{BUILD_NAME}.exe"
        if not exe_path.is_file():
            return None
        zip_path = dist_dir / f"{PROGRAM_SLUG}-{APP_VERSION}-windows.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.write(exe_path, arcname=exe_path.name)
            if license_file.is_file():
                zf.write(license_file, arcname=license_file.name)
        return zip_path

    app_path = dist_dir / f"{BUILD_NAME}.app"
    if not app_path.is_dir():
        return None
    zip_path = dist_dir / f"{PROGRAM_SLUG}-{APP_VERSION}-macos.zip"
    if zip_path.exists():
        zip_path.unlink()
    # macOS .app 번들의 심볼릭 링크와 실행 권한을 보존하기 위해 ditto 사용
    res = subprocess.run(
        ["ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(app_path), str(zip_path)],
        check=False,
    )
    return zip_path if res.returncode == 0 else None


def build() -> int:
    is_win = sys.platform.startswith("win")
    sep = ";" if is_win else ":"

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        BUILD_NAME,
        "--paths",
        str(SRC_DIR),
    ]

    if is_win:
        cmd.append("--onefile")
        sumatra = ROOT / "resources" / "bin" / "SumatraPDF.exe"
        if not sumatra.is_file():
            print(
                "[경고] resources/bin/SumatraPDF.exe가 없습니다. "
                "Windows 무음 PDF 인쇄를 위해 SumatraPDF 포터블 실행파일을 먼저 배치해 주세요.",
                file=sys.stderr,
            )
        else:
            cmd.extend(["--add-binary", f"{sumatra}{sep}resources/bin"])

        license_file = ROOT / "THIRD_PARTY_LICENSES.md"
        if license_file.is_file():
            cmd.extend(["--add-data", f"{license_file}{sep}."])
    else:
        # macOS는 .app 번들로 생성
        cmd.append("--onedir")

    # 커스텀 앱 아이콘(.ico / .icns) 자동 생성 및 PyInstaller에 적용 (build/icons는 gitignore 대상)
    try:
        from auto_print.ui.icons import generate_build_icons

        ico_path, icns_path = generate_build_icons(ROOT / "build" / "icons")
        icon_file = ico_path if is_win else (icns_path or ico_path)
        if icon_file and icon_file.is_file():
            cmd.extend(["--icon", str(icon_file)])
            print(f"앱 아이콘 적용: {icon_file}")
    except Exception as exc:
        print(f"[경고] 앱 아이콘 생성 건너뜀: {exc}", file=sys.stderr)

    cmd.append(str(ROOT / "main.py"))

    print("실행 명령:", " ".join(cmd))
    exit_code = subprocess.call(cmd, cwd=str(ROOT))
    if exit_code != 0:
        return exit_code

    zip_path = _package_release_zip(is_win)
    if zip_path:
        print(f"배포 ZIP 생성 완료: {zip_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(build())
