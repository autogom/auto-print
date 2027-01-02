"""애플리케이션 상수, API 설정 및 사용자 설정 저장/불러오기."""

from __future__ import annotations

import json
import os
import platform
import sys
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

# 오토곰 공개 API 및 앱 식별 상수
API_BASE_URL: str = os.environ.get(
    "AUTOGOM_API_BASE_URL", "https://www.autogom.me"
).rstrip("/")
PROGRAM_SLUG: str = "auto-print"
APP_NAME: str = "Auto Print"
APP_VERSION: str = "1.1.2"
API_TIMEOUT_SECONDS: float = 4.0

# 기본 사용자 설정 상수
DEFAULT_PREFIX: str = "[출력완료]_"
DEFAULT_STABILITY_SECONDS: float = 1.5

# 지원 파일 확장자 그룹 (그룹 키, UI 표시명, 소문자 확장자 튜플)
PDF_EXTENSIONS: tuple[str, ...] = (".pdf",)
IMAGE_EXTENSIONS: tuple[str, ...] = (".png", ".jpg", ".jpeg", ".bmp", ".webp", ".tif", ".tiff", ".gif")
TEXT_EXTENSIONS: tuple[str, ...] = (".txt", ".csv", ".log", ".md", ".html", ".htm")

FILE_EXTENSION_GROUPS: list[tuple[str, str, tuple[str, ...]]] = [
    ("pdf", "PDF (.pdf)", PDF_EXTENSIONS),
    ("image", "이미지 (PNG·JPG·TIFF 등)", IMAGE_EXTENSIONS),
    ("text", "텍스트·HTML (TXT·MD·HTML 등)", TEXT_EXTENSIONS),
]
DEFAULT_FILE_GROUPS: list[str] = ["pdf"]


def resolve_enabled_extensions(groups: list[str] | tuple[str, ...] | None) -> tuple[str, ...]:
    """선택된 확장자 그룹 키 목록을 실제 지원 확장자 튜플로 변환합니다."""
    group_map = {key: exts for key, _, exts in FILE_EXTENSION_GROUPS}
    selected = groups if groups else DEFAULT_FILE_GROUPS
    exts: list[str] = []
    for key in selected:
        for ext in group_map.get(str(key).strip().lower(), ()):
            if ext not in exts:
                exts.append(ext)
    return tuple(exts) if exts else PDF_EXTENSIONS

# UI 선택 옵션 목록 (내부값, 표시명)
PAPER_SIZE_OPTIONS: list[tuple[str, str]] = [
    ("default", "프린터 기본값"),
    ("A4", "A4"),
    ("A3", "A3"),
    ("Letter", "Letter"),
    ("Legal", "Legal"),
    ("B5", "B5"),
]

DUPLEX_OPTIONS: list[tuple[str, str]] = [
    ("simplex", "단면"),
    ("duplexlong", "양면 (긴 쪽 넘김)"),
    ("duplexshort", "양면 (짧은 쪽 넘김)"),
]

COLOR_OPTIONS: list[tuple[str, str]] = [
    ("monochrome", "흑백"),
    ("color", "컬러"),
]

EXISTING_FILE_MODES: list[tuple[str, str]] = [
    ("new_only", "감시 시작 이후 새로 들어오는 파일만 출력"),
    ("include_existing", "감시 시작 시 말머리가 없는 기존 파일도 모두 출력"),
]

USAGE_TIPS: list[str] = [
    "여러 폴더를 동시에 등록해 한꺼번에 자동 인쇄를 감시할 수 있습니다.",
    "PDF뿐만 아니라 이미지(PNG/JPG 등)와 텍스트·HTML 파일도 체크박스로 선택해 자동 인쇄할 수 있습니다.",
    "감시를 켜지 않아도 '파일 즉시 출력' 버튼으로 선택한 파일을 바로 인쇄할 수 있습니다.",
    "용량이 큰 파일은 복사가 완전히 끝난 뒤 자동으로 출력됩니다.",
    "출력이 끝나면 지정한 말머리가 파일명 앞에 자동으로 붙어 중복 출력을 막습니다.",
    "같은 이름의 출력 완료 파일이 이미 있으면 번호를 붙여 덮어쓰지 않습니다.",
]


def get_platform_name() -> str:
    """현재 실행 OS 이름을 표준 문자열로 반환합니다."""
    system = platform.system().lower()
    if system == "darwin" or sys.platform == "darwin":
        return "macOS"
    if system == "windows" or sys.platform.startswith("win"):
        return "Windows"
    return "Linux"


def get_config_dir() -> Path:
    """OS별 사용자 설정 저장 디렉토리를 반환합니다."""
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / "AutoPrint"
    elif sys.platform.startswith("win"):
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) / "AutoPrint" if appdata else Path.home() / ".auto-print"
    else:
        xdg = os.environ.get("XDG_CONFIG_HOME")
        base = Path(xdg) / "auto-print" if xdg else Path.home() / ".config" / "auto-print"
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_settings_path() -> Path:
    return get_config_dir() / "settings.json"


@dataclass
class UserSettings:
    watch_folders: list[str] = field(default_factory=list)
    enabled_file_groups: list[str] = field(default_factory=lambda: list(DEFAULT_FILE_GROUPS))
    filename_prefix: str = DEFAULT_PREFIX
    existing_file_mode: str = "new_only"  # "new_only" | "include_existing"
    printer_name: str = ""
    paper_size: str = "default"
    duplex: str = "simplex"
    color: str = "monochrome"
    daily_stats_date: str = ""
    daily_printed_count: int = 0
    install_telemetry_sent: bool = False

    def ensure_today_stats(self) -> None:
        today = date.today().isoformat()
        if self.daily_stats_date != today:
            self.daily_stats_date = today
            self.daily_printed_count = 0


def load_settings(path: Path | None = None) -> UserSettings:
    """저장된 사용자 설정을 불러옵니다. 파일이 없거나 손상되면 기본값을 반환합니다."""
    settings_path = path or get_settings_path()
    settings = UserSettings()
    if settings_path.exists():
        try:
            raw = json.loads(settings_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                # 이전 단일 폴더 설정(watch_folder) 호환 마이그레이션
                legacy_folder = raw.get("watch_folder")
                folders = raw.get("watch_folders")
                if not isinstance(folders, list):
                    folders = [legacy_folder] if isinstance(legacy_folder, str) and legacy_folder.strip() else []
                raw["watch_folders"] = [
                    str(f).strip() for f in folders if isinstance(f, str) and f.strip()
                ]
                valid_group_keys = {key for key, _, _ in FILE_EXTENSION_GROUPS}
                raw_groups = raw.get("enabled_file_groups")
                if isinstance(raw_groups, list):
                    cleaned_groups = [
                        str(g).strip().lower()
                        for g in raw_groups
                        if isinstance(g, str) and str(g).strip().lower() in valid_group_keys
                    ]
                    raw["enabled_file_groups"] = cleaned_groups or list(DEFAULT_FILE_GROUPS)

                valid_fields = {f for f in UserSettings.__dataclass_fields__}
                filtered = {k: v for k, v in raw.items() if k in valid_fields}
                settings = UserSettings(**filtered)
        except (OSError, ValueError, TypeError):
            settings = UserSettings()
    settings.ensure_today_stats()
    return settings


def save_settings(settings: UserSettings, path: Path | None = None) -> None:
    """사용자 설정을 JSON 파일로 저장합니다."""
    settings.ensure_today_stats()
    settings_path = path or get_settings_path()
    settings_path.parent.mkdir(parents=True, exist_ok=True)
    settings_path.write_text(
        json.dumps(asdict(settings), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
