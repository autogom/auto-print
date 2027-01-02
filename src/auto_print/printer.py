"""macOS(CUPS lp) 및 Windows(번들 SumatraPDF.exe) 크로스플랫폼 PDF 인쇄 모듈."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PrintOptions:
    printer_name: str
    paper_size: str = "default"  # default | A4 | A3 | Letter | Legal | B5
    duplex: str = "simplex"  # simplex | duplexlong | duplexshort
    color: str = "monochrome"  # monochrome | color


@dataclass(frozen=True)
class PrintResult:
    success: bool
    message: str
    command: list[str]


def _subprocess_kwargs() -> dict:
    """Windows에서 콘솔 창이 깜빡이지 않도록 subprocess 옵션을 반환합니다."""
    kwargs: dict = {}
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return kwargs


def find_sumatra_executable() -> Path | None:
    """번들 또는 로컬에 포함된 SumatraPDF.exe 경로를 찾습니다."""
    candidates: list[Path] = []

    # 1) PyInstaller 번들 내부 경로
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "resources" / "bin" / "SumatraPDF.exe")
        candidates.append(Path(meipass) / "SumatraPDF.exe")

    # 2) 실행파일 옆 경로
    exe_dir = Path(sys.executable).resolve().parent
    candidates.append(exe_dir / "resources" / "bin" / "SumatraPDF.exe")
    candidates.append(exe_dir / "SumatraPDF.exe")

    # 3) 개발 환경 프로젝트 루트 기준 경로
    project_root = Path(__file__).resolve().parents[2]
    candidates.append(project_root / "resources" / "bin" / "SumatraPDF.exe")

    for path in candidates:
        if path.is_file():
            return path

    # 4) 시스템 PATH Fallback
    in_path = shutil.which("SumatraPDF.exe") or shutil.which("SumatraPDF")
    return Path(in_path) if in_path else None


def list_printers() -> tuple[list[str], str]:
    """OS에 설치된 프린터 목록과 기본 프린터 이름을 반환합니다."""
    if sys.platform == "darwin" or sys.platform.startswith("linux"):
        return _list_printers_cups()
    if sys.platform.startswith("win"):
        return _list_printers_windows()
    return [], ""


def parse_cups_printers_from_v(output: str) -> list[str]:
    """`lpstat -v` 출력에서 한국어/영문 등 로케일에 관계없이 프린터 큐 이름을 추출합니다."""
    printers: list[str] = []
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line or ":" not in line:
            continue
        left = line.split(":", 1)[0].strip()
        name = ""
        if left.startswith("device for "):
            name = left[len("device for ") :].strip()
        elif left.endswith("의 장치"):
            name = left[: -len("의 장치")].strip()
        elif left.endswith("에 대한 장치"):
            name = left[: -len("에 대한 장치")].strip()
        if name and name not in printers:
            printers.append(name)
    return printers


def parse_cups_printers_from_e(output: str) -> list[str]:
    """`lpstat -e` 출력(한 줄에 큐 이름 하나)에서 프린터 목록을 추출합니다."""
    printers: list[str] = []
    for raw_line in output.splitlines():
        name = raw_line.strip()
        if name and " " not in name and name not in printers:
            printers.append(name)
    return printers


def _list_printers_cups() -> tuple[list[str], str]:
    printers: list[str] = []
    default_printer = ""

    # 1) 설정된 로컬 프린터 큐 목록 조회 (`lpstat -v`는 한국어/영문 모두 파싱 가능)
    try:
        res_v = subprocess.run(
            ["lpstat", "-v"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if res_v.returncode == 0 and res_v.stdout.strip():
            printers = parse_cups_printers_from_v(res_v.stdout)
    except (OSError, subprocess.SubprocessError):
        pass

    # 2) 기타 로케일 대비: 로케일 무관한 `lpstat -e` Fallback
    if not printers:
        try:
            res_e = subprocess.run(
                ["lpstat", "-e"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if res_e.returncode == 0 and res_e.stdout.strip():
                printers = parse_cups_printers_from_e(res_e.stdout)
        except (OSError, subprocess.SubprocessError):
            pass

    # 3) 기본 프린터 조회
    try:
        res_def = subprocess.run(
            ["lpstat", "-d"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        if res_def.returncode == 0 and ":" in res_def.stdout:
            default_printer = res_def.stdout.split(":", 1)[1].strip()
    except (OSError, subprocess.SubprocessError):
        pass

    if default_printer and default_printer not in printers:
        printers.insert(0, default_printer)

    return printers, default_printer


def _list_printers_windows() -> tuple[list[str], str]:
    printers: list[str] = []
    default_printer = ""

    ps_script = (
        "Get-CimInstance -ClassName Win32_Printer | "
        "Select-Object Name, Default | ConvertTo-Json -Compress"
    )
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
            **_subprocess_kwargs(),
        )
        if res.returncode == 0 and res.stdout.strip():
            data = json.loads(res.stdout)
            if isinstance(data, dict):
                data = [data]
            if isinstance(data, list):
                for item in data:
                    name = str(item.get("Name") or "").strip()
                    if name:
                        printers.append(name)
                        if item.get("Default"):
                            default_printer = name
    except (OSError, subprocess.SubprocessError, ValueError):
        pass

    return printers, default_printer


def build_macos_lp_command(pdf_path: Path, options: PrintOptions) -> list[str]:
    """macOS/Linux CUPS `lp` 인쇄 명령어 인자를 생성합니다."""
    cmd = ["lp"]
    if options.printer_name:
        cmd.extend(["-d", options.printer_name])

    if options.paper_size and options.paper_size != "default":
        cmd.extend(["-o", f"media={options.paper_size}"])

    duplex_map = {
        "simplex": "one-sided",
        "duplexlong": "two-sided-long-edge",
        "duplexshort": "two-sided-short-edge",
    }
    sides = duplex_map.get(options.duplex, "one-sided")
    cmd.extend(["-o", f"sides={sides}"])

    if options.color == "monochrome":
        cmd.extend(["-o", "ColorModel=Gray"])
    elif options.color == "color":
        cmd.extend(["-o", "ColorModel=RGB"])

    cmd.append(str(pdf_path))
    return cmd


def build_windows_sumatra_command(
    pdf_path: Path,
    options: PrintOptions,
    sumatra_path: Path,
) -> list[str]:
    """Windows SumatraPDF 무음 인쇄 명령어 인자를 생성합니다."""
    cmd = [str(sumatra_path)]
    if options.printer_name:
        cmd.extend(["-print-to", options.printer_name])
    else:
        cmd.append("-print-to-default")

    settings: list[str] = []
    if options.paper_size and options.paper_size != "default":
        settings.append(f"paper={options.paper_size}")

    if options.duplex in ("simplex", "duplexlong", "duplexshort"):
        settings.append(options.duplex)

    if options.color in ("monochrome", "color"):
        settings.append(options.color)

    if settings:
        cmd.extend(["-print-settings", ",".join(settings)])

    cmd.extend(["-silent", str(pdf_path)])
    return cmd


def print_pdf(
    pdf_path: Path,
    options: PrintOptions,
    timeout_seconds: int = 60,
) -> PrintResult:
    """OS 인쇄 스풀러로 PDF를 전송합니다. 정상 전달되면 성공으로 간주합니다."""
    if not pdf_path.is_file():
        return PrintResult(False, f"파일을 찾을 수 없습니다: {pdf_path.name}", [])

    if sys.platform.startswith("win"):
        sumatra = find_sumatra_executable()
        if not sumatra:
            return PrintResult(
                False,
                "SumatraPDF.exe를 찾을 수 없습니다. resources/bin/SumatraPDF.exe를 확인하세요.",
                [],
            )
        cmd = build_windows_sumatra_command(pdf_path, options, sumatra)
    else:
        cmd = build_macos_lp_command(pdf_path, options)

    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
            **_subprocess_kwargs(),
        )
        if res.returncode == 0:
            return PrintResult(True, "인쇄 스풀러 전달 완료", cmd)

        err_msg = (res.stderr or res.stdout or f"종료 코드 {res.returncode}").strip()
        return PrintResult(False, f"인쇄 실패: {err_msg}", cmd)
    except subprocess.TimeoutExpired:
        return PrintResult(False, "인쇄 요청 시간이 초과되었습니다.", cmd)
    except OSError as exc:
        return PrintResult(False, f"인쇄 명령 실행 오류: {exc}", cmd)


def read_text_with_fallback(file_path: Path) -> str:
    """UTF-8 및 한국어 Windows 인코딩(CP949/EUC-KR)을 순차 시도해 텍스트 파일을 읽습니다."""
    raw = file_path.read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "cp949", "euc-kr"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


_qt_print_bridge = None


def init_qt_print_bridge() -> None:
    """Qt 메인 GUI 스레드에서 호출되어 백그라운드 인쇄 요청을 안전하게 중계할 브리지를 초기화합니다."""
    global _qt_print_bridge
    if _qt_print_bridge is not None:
        return
    try:
        from PySide6.QtCore import QObject, Qt, Signal

        class _QtMainThreadPrintBridge(QObject):
            _requested = Signal(object)

            def __init__(self) -> None:
                super().__init__()
                self._requested.connect(self._execute, Qt.ConnectionType.QueuedConnection)

            def _execute(self, job: dict) -> None:
                try:
                    job["result"] = job["fn"]()
                except Exception as exc:
                    job["error"] = exc
                finally:
                    job["done"].set()

        _qt_print_bridge = _QtMainThreadPrintBridge()
    except Exception:
        _qt_print_bridge = None


def _run_on_qt_main_thread(fn, timeout_seconds: int = 60):
    """QPrinter/QTextDocument 렌더링이 macOS·Windows 모두에서 안전하도록 Qt 메인 스레드에서 실행합니다."""
    import threading
    from PySide6.QtCore import QThread
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        raise RuntimeError("Qt GUI 애플리케이션이 초기화되지 않아 이미지/텍스트 인쇄를 실행할 수 없습니다.")

    if QThread.currentThread() == app.thread():
        return fn()

    if _qt_print_bridge is None:
        raise RuntimeError("Qt 인쇄 브리지가 초기화되지 않았습니다.")

    done = threading.Event()
    job: dict = {"fn": fn, "done": done, "result": None, "error": None}
    _qt_print_bridge._requested.emit(job)
    if not done.wait(timeout=max(5, int(timeout_seconds))):
        raise TimeoutError("인쇄 렌더링 대기 시간이 초과되었습니다.")
    if job["error"] is not None:
        raise job["error"]
    return job["result"]


def _configure_qprinter(options: PrintOptions):
    """PrintOptions를 PySide6 QPrinter 설정으로 매핑합니다."""
    from PySide6.QtGui import QPageLayout, QPageSize
    from PySide6.QtPrintSupport import QPrinter

    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    if options.printer_name:
        printer.setPrinterName(options.printer_name)

    page_size_map = {
        "A4": QPageSize.PageSizeId.A4,
        "A3": QPageSize.PageSizeId.A3,
        "Letter": QPageSize.PageSizeId.Letter,
        "Legal": QPageSize.PageSizeId.Legal,
        "B5": QPageSize.PageSizeId.B5,
    }
    if options.paper_size in page_size_map:
        printer.setPageSize(QPageSize(page_size_map[options.paper_size]))

    duplex_map = {
        "simplex": QPrinter.DuplexMode.DuplexNone,
        "duplexlong": QPrinter.DuplexMode.DuplexLongSide,
        "duplexshort": QPrinter.DuplexMode.DuplexShortSide,
    }
    printer.setDuplex(duplex_map.get(options.duplex, QPrinter.DuplexMode.DuplexNone))

    if options.color == "monochrome":
        printer.setColorMode(QPrinter.ColorMode.GrayScale)
    else:
        printer.setColorMode(QPrinter.ColorMode.Color)

    printer.setPageOrientation(QPageLayout.Orientation.Portrait)
    return printer


def _render_image_to_qprinter(image_path: Path, options: PrintOptions) -> PrintResult:
    from PySide6.QtCore import QRect, Qt
    from PySide6.QtGui import QImageReader, QPageLayout, QPainter
    from PySide6.QtPrintSupport import QPrinter

    reader = QImageReader(str(image_path))
    reader.setAutoTransform(True)
    if not reader.canRead():
        return PrintResult(False, f"이미지 파일을 읽을 수 없습니다: {image_path.name}", ["qt:image"])

    image_count = max(1, reader.imageCount())
    first_image = reader.read()
    if first_image.isNull():
        return PrintResult(False, f"이미지 디코딩 실패: {image_path.name}", ["qt:image"])

    printer = _configure_qprinter(options)
    if first_image.width() > first_image.height():
        printer.setPageOrientation(QPageLayout.Orientation.Landscape)

    painter = QPainter()
    if not painter.begin(printer):
        return PrintResult(False, "프린터 출력 장치를 열 수 없습니다.", ["qt:image"])

    try:
        for idx in range(image_count):
            img = first_image if idx == 0 else reader.read()
            if img.isNull():
                break
            if idx > 0:
                printer.newPage()
            page_rect = printer.pageRect(QPrinter.Unit.DevicePixel).toRect()
            scaled = img.scaled(
                page_rect.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            x = page_rect.x() + (page_rect.width() - scaled.width()) // 2
            y = page_rect.y() + (page_rect.height() - scaled.height()) // 2
            painter.drawImage(QRect(x, y, scaled.width(), scaled.height()), scaled)
    finally:
        painter.end()

    return PrintResult(True, "이미지 인쇄 스풀러 전달 완료", ["qt:image", str(image_path)])


def _render_text_to_qprinter(text_path: Path, options: PrintOptions) -> PrintResult:
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QFont, QPageLayout, QTextDocument

    content = read_text_with_fallback(text_path)
    printer = _configure_qprinter(options)
    printer.setPageMargins(QMarginsF(12, 12, 12, 12), QPageLayout.Unit.Millimeter)

    doc = QTextDocument()
    font = QFont("Malgun Gothic" if sys.platform.startswith("win") else "Apple SD Gothic Neo", 10)
    doc.setDefaultFont(font)

    suffix = text_path.suffix.lower()
    if suffix in (".html", ".htm"):
        doc.setHtml(content)
    elif suffix == ".md":
        doc.setMarkdown(content)
    else:
        doc.setPlainText(content)

    doc.print_(printer)
    return PrintResult(True, "텍스트/HTML 인쇄 스풀러 전달 완료", ["qt:text", str(text_path)])


def print_file(
    file_path: Path,
    options: PrintOptions,
    timeout_seconds: int = 60,
) -> PrintResult:
    """확장자 유형(PDF, 이미지, 텍스트/HTML)에 맞는 엔진으로 무음 인쇄합니다."""
    from .config import IMAGE_EXTENSIONS, PDF_EXTENSIONS, TEXT_EXTENSIONS

    if not file_path.is_file():
        return PrintResult(False, f"파일을 찾을 수 없습니다: {file_path.name}", [])

    suffix = file_path.suffix.lower()
    if suffix in PDF_EXTENSIONS:
        return print_pdf(file_path, options, timeout_seconds=timeout_seconds)

    if suffix in IMAGE_EXTENSIONS:
        try:
            return _run_on_qt_main_thread(
                lambda: _render_image_to_qprinter(file_path, options),
                timeout_seconds=timeout_seconds,
            )
        except Exception as exc:
            return PrintResult(False, f"이미지 인쇄 실패: {exc}", ["qt:image", str(file_path)])

    if suffix in TEXT_EXTENSIONS:
        try:
            return _run_on_qt_main_thread(
                lambda: _render_text_to_qprinter(file_path, options),
                timeout_seconds=timeout_seconds,
            )
        except Exception as exc:
            return PrintResult(False, f"텍스트/HTML 인쇄 실패: {exc}", ["qt:text", str(file_path)])

    return PrintResult(False, f"지원하지 않는 파일 형식입니다: {suffix or '(확장자 없음)'}", [])
