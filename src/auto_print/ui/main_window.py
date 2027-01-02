"""Auto Print 메인 윈도우 UI (PySide6)."""

from __future__ import annotations

import webbrowser
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QPixmap, QTextCursor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..api_client import AffiliateItem, AutogomApiClient, UpdateInfo
from ..config import (
    API_BASE_URL,
    APP_NAME,
    APP_VERSION,
    COLOR_OPTIONS,
    DEFAULT_FILE_GROUPS,
    DEFAULT_PREFIX,
    DUPLEX_OPTIONS,
    FILE_EXTENSION_GROUPS,
    IMAGE_EXTENSIONS,
    PAPER_SIZE_OPTIONS,
    PDF_EXTENSIONS,
    TEXT_EXTENSIONS,
    USAGE_TIPS,
    UserSettings,
    load_settings,
    resolve_enabled_extensions,
    save_settings,
)
from ..file_ops import batch_rename_with_prefix, scan_unprinted_files
from ..printer import PrintOptions, init_qt_print_bridge
from ..updater import PreparedUpdate, UpdateError, format_file_size, is_frozen_app, launch_updater
from ..watcher import AutoPrintWatcher, WatchConfig
from .icons import create_app_icon, render_app_icon_pixmap
from .workers import (
    AffiliateWorker,
    ImmediatePrintWorker,
    PrinterListWorker,
    TelemetryWorker,
    UpdateCheckWorker,
    UpdateDownloadWorker,
)

APP_STYLESHEET = """
QMainWindow {
    background-color: #f4f6f9;
}
QWidget {
    font-family: -apple-system, "Apple SD Gothic Neo", "Malgun Gothic", "Segoe UI", sans-serif;
    font-size: 13px;
    color: #1f2937;
}
QFrame#Card {
    background-color: #ffffff;
    border: 1px solid #e5e7eb;
    border-radius: 10px;
}
QFrame#StatsTipCard {
    background-color: #eff6ff;
    border: 1px solid #bfdbfe;
    border-radius: 10px;
}
QFrame#BannerCard {
    background-color: #ffffff;
    border: 1px solid #e5e7eb;
    border-radius: 10px;
}
QFrame#BannerCard:hover {
    border-color: #93c5fd;
    background-color: #f8fafc;
}
QLabel#AppTitle {
    font-size: 18px;
    font-weight: 700;
    color: #111827;
}
QLabel#VersionLabel {
    font-size: 12px;
    color: #6b7280;
}
QLabel#SectionTitle {
    font-size: 13px;
    font-weight: 700;
    color: #374151;
}
QLabel#StatusIdle {
    background-color: #e5e7eb;
    color: #374151;
    border-radius: 11px;
    padding: 3px 10px;
    font-weight: 600;
    font-size: 12px;
}
QLabel#StatusRunning {
    background-color: #dcfce7;
    color: #166534;
    border-radius: 11px;
    padding: 3px 10px;
    font-weight: 600;
    font-size: 12px;
}
QLabel#StatsSummary {
    font-size: 13px;
    font-weight: 700;
    color: #1e3a8a;
}
QLabel#TipText {
    font-size: 12px;
    color: #1d4ed8;
}
QLabel#PlatformBadge {
    background-color: #f3f4f6;
    color: #4b5563;
    border-radius: 4px;
    padding: 2px 6px;
    font-size: 11px;
    font-weight: 600;
}
QLabel#DisclosureLabel {
    font-size: 11px;
    color: #6b7280;
}
QLineEdit, QComboBox {
    background-color: #ffffff;
    color: #111827;
    border: 1px solid #d1d5db;
    border-radius: 6px;
    padding: 6px 8px;
    min-height: 20px;
    selection-background-color: #2563eb;
    selection-color: #ffffff;
}
QLineEdit:focus, QComboBox:focus {
    border-color: #2563eb;
}
QLineEdit:disabled, QComboBox:disabled {
    background-color: #f3f4f6;
    color: #6b7280;
}
QListWidget#FolderList {
    background-color: #ffffff;
    color: #111827;
    border: 1px solid #d1d5db;
    border-radius: 6px;
    padding: 2px;
    outline: 0;
}
QListWidget#FolderList::item {
    padding: 5px 8px;
    border-radius: 4px;
    color: #111827;
    background-color: #ffffff;
}
QListWidget#FolderList::item:selected {
    background-color: #2563eb;
    color: #ffffff;
}
QListWidget#FolderList:disabled {
    background-color: #f3f4f6;
    color: #6b7280;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border-left: 1px solid #e5e7eb;
    border-top-right-radius: 6px;
    border-bottom-right-radius: 6px;
    background-color: #f9fafb;
}
QComboBox QAbstractItemView {
    background-color: #ffffff;
    color: #111827;
    border: 1px solid #cbd5e1;
    selection-background-color: #2563eb;
    selection-color: #ffffff;
    outline: 0;
}
QComboBox QAbstractItemView::item {
    padding: 6px 10px;
    color: #111827;
    background-color: #ffffff;
}
QComboBox QAbstractItemView::item:hover,
QComboBox QAbstractItemView::item:selected {
    background-color: #2563eb;
    color: #ffffff;
}
QRadioButton {
    color: #1f2937;
    spacing: 6px;
}
QRadioButton:disabled {
    color: #6b7280;
}
QRadioButton::indicator {
    width: 14px;
    height: 14px;
    border-radius: 9px;
    border: 2px solid #9ca3af;
    background-color: #ffffff;
}
QRadioButton::indicator:checked {
    width: 8px;
    height: 8px;
    border-radius: 9px;
    border: 5px solid #2563eb;
    background-color: #ffffff;
}
QRadioButton::indicator:disabled {
    border-color: #d1d5db;
    background-color: #f3f4f6;
}
QCheckBox {
    color: #1f2937;
    spacing: 6px;
    padding: 2px 4px 2px 0;
    min-height: 22px;
}
QCheckBox:disabled {
    color: #6b7280;
}
QPushButton {
    background-color: #ffffff;
    color: #1f2937;
    border: 1px solid #d1d5db;
    border-radius: 6px;
    padding: 6px 12px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #f3f4f6;
    border-color: #9ca3af;
    color: #111827;
}
QPushButton:pressed {
    background-color: #e5e7eb;
}
QPushButton:disabled {
    background-color: #f3f4f6;
    color: #9ca3af;
    border-color: #e5e7eb;
}
QPushButton#PrimaryButton {
    background-color: #2563eb;
    border: 1px solid #2563eb;
    color: #ffffff;
    padding: 8px 18px;
    font-size: 14px;
}
QPushButton#PrimaryButton:hover {
    background-color: #1d4ed8;
    color: #ffffff;
}
QPushButton#SecondaryActionButton {
    background-color: #0f766e;
    border: 1px solid #0f766e;
    color: #ffffff;
    padding: 8px 16px;
    font-size: 14px;
}
QPushButton#SecondaryActionButton:hover {
    background-color: #115e59;
    color: #ffffff;
}
QPushButton#SecondaryActionButton:disabled {
    background-color: #99f6e4;
    border-color: #99f6e4;
    color: #ffffff;
}
QPushButton#DangerButton {
    background-color: #dc2626;
    border: 1px solid #dc2626;
    color: #ffffff;
    padding: 8px 18px;
    font-size: 14px;
}
QPushButton#DangerButton:hover {
    background-color: #b91c1c;
    color: #ffffff;
}
QMessageBox, QDialog {
    background-color: #ffffff;
    color: #111827;
}
QMessageBox QLabel {
    color: #111827;
}
QTextEdit#LogView {
    background-color: #111827;
    color: #e5e7eb;
    border: 1px solid #1f2937;
    border-radius: 8px;
    font-family: Menlo, Consolas, "Courier New", monospace;
    font-size: 12px;
    padding: 6px;
}
"""


class ClickableBannerFrame(QFrame):
    """클릭 시 지정된 URL을 기본 브라우저로 여는 배너 카드."""

    clicked = Signal()

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("BannerCard")
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class MainWindow(QMainWindow):
    """Auto Print 메인 GUI 윈도우."""

    log_signal = Signal(str, str)
    stats_signal = Signal(int, int, int)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.setWindowIcon(create_app_icon())
        self.setMinimumSize(720, 700)
        self.resize(760, 820)
        self.setStyleSheet(APP_STYLESHEET)
        init_qt_print_bridge()

        self._settings: UserSettings = load_settings()
        self._api_client = AutogomApiClient()
        self._watcher: AutoPrintWatcher | None = None
        self._workers: list[object] = []
        self._file_group_checks: dict[str, QCheckBox] = {}
        self._update_download_worker: UpdateDownloadWorker | None = None
        self._update_progress_dialog: QProgressDialog | None = None
        self._pending_update_info: UpdateInfo | None = None

        self._watcher_pending_count = 0
        self._manual_pending_count = 0
        self._failed_count = 0
        self._tip_index = 0
        self._banner_url = API_BASE_URL

        self.log_signal.connect(self._append_log)
        self.stats_signal.connect(self._update_watcher_stats)

        self._build_ui()
        self._apply_settings_to_ui()
        self._update_stats_card()
        self._start_tip_timer()

        # 앱 시작 시 백그라운드 작업 실행 (UI 멈춤 방지)
        self._refresh_printers()
        self._send_startup_telemetry()
        self._check_updates(is_manual=False)
        self._load_affiliate_banner()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(8)

        # 1) 최상단 어필리에이트 배너 (API 실패/null 시 오토곰 자사 안내 카드로 대체)
        self._banner_card = ClickableBannerFrame()
        self._banner_card.clicked.connect(self._open_banner_url)
        banner_outer = QVBoxLayout(self._banner_card)
        banner_outer.setContentsMargins(12, 10, 12, 10)
        banner_outer.setSpacing(6)

        banner_row = QHBoxLayout()
        banner_row.setSpacing(12)

        self._banner_thumb = QLabel()
        self._banner_thumb.setFixedSize(64, 64)
        self._banner_thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._banner_thumb.setStyleSheet(
            "background-color: #f3f4f6; border-radius: 6px; color: #2563eb; font-weight: 700;"
        )
        banner_row.addWidget(self._banner_thumb)

        banner_text_col = QVBoxLayout()
        banner_text_col.setSpacing(4)

        badge_row = QHBoxLayout()
        badge_row.setSpacing(6)
        self._banner_badge = QLabel("오토곰")
        self._banner_badge.setObjectName("PlatformBadge")
        badge_row.addWidget(self._banner_badge)
        badge_row.addStretch()
        banner_text_col.addLayout(badge_row)

        self._banner_title = QLabel("오토곰에서 더 많은 업무 자동화 도구를 만나보세요")
        self._banner_title.setWordWrap(True)
        self._banner_title.setStyleSheet("font-weight: 600; font-size: 13px; color: #111827;")
        banner_text_col.addWidget(self._banner_title)

        self._banner_sub = QLabel(f"클릭하여 {API_BASE_URL} 바로가기 →")
        self._banner_sub.setStyleSheet("font-size: 12px; color: #2563eb;")
        banner_text_col.addWidget(self._banner_sub)

        banner_row.addLayout(banner_text_col, 1)
        banner_outer.addLayout(banner_row)

        self._disclosure_label = QLabel("")
        self._disclosure_label.setObjectName("DisclosureLabel")
        self._disclosure_label.setWordWrap(True)
        self._disclosure_label.setVisible(False)
        banner_outer.addWidget(self._disclosure_label)

        self._support_note_label = QLabel(
            "제휴 링크를 통해 발생한 수익은 무료 프로그램 유지·개발에 사용됩니다."
        )
        self._support_note_label.setObjectName("DisclosureLabel")
        self._support_note_label.setWordWrap(True)
        self._support_note_label.setVisible(False)
        banner_outer.addWidget(self._support_note_label)

        root.addWidget(self._banner_card)
        self._show_fallback_banner()

        # 2) 헤더 바
        header = QHBoxLayout()
        title_box = QHBoxLayout()
        title_box.setSpacing(8)
        app_icon_lbl = QLabel()
        app_icon_lbl.setFixedSize(28, 28)
        app_icon_lbl.setPixmap(
            render_app_icon_pixmap(56).scaled(
                28,
                28,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )
        title_lbl = QLabel(APP_NAME)
        title_lbl.setObjectName("AppTitle")
        version_lbl = QLabel(f"v{APP_VERSION}")
        version_lbl.setObjectName("VersionLabel")
        self._status_badge = QLabel("대기 중")
        self._status_badge.setObjectName("StatusIdle")
        title_box.addWidget(app_icon_lbl)
        title_box.addWidget(title_lbl)
        title_box.addWidget(version_lbl)
        title_box.addWidget(self._status_badge)
        header.addLayout(title_box)
        header.addStretch()

        self._update_btn = QPushButton("업데이트 확인")
        self._update_btn.clicked.connect(lambda: self._check_updates(is_manual=True))
        header.addWidget(self._update_btn)
        root.addLayout(header)

        # 2) 항상 표시되는 "오늘의 출력 요약 + 사용 팁" 카드
        stats_card = QFrame()
        stats_card.setObjectName("StatsTipCard")
        stats_layout = QVBoxLayout(stats_card)
        stats_layout.setContentsMargins(14, 10, 14, 10)
        stats_layout.setSpacing(4)

        stats_top = QHBoxLayout()
        self._stats_label = QLabel()
        self._stats_label.setObjectName("StatsSummary")
        stats_top.addWidget(self._stats_label)
        stats_top.addStretch()

        next_tip_btn = QPushButton("다음 팁")
        next_tip_btn.setFixedHeight(24)
        next_tip_btn.clicked.connect(self._next_tip)
        stats_top.addWidget(next_tip_btn)
        stats_layout.addLayout(stats_top)

        self._tip_label = QLabel()
        self._tip_label.setObjectName("TipText")
        self._tip_label.setWordWrap(True)
        stats_layout.addWidget(self._tip_label)
        root.addWidget(stats_card)

        # 3) 감시 및 인쇄 설정 카드
        settings_card = QFrame()
        settings_card.setObjectName("Card")
        settings_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        settings_layout = QVBoxLayout(settings_card)
        settings_layout.setContentsMargins(14, 10, 14, 10)
        settings_layout.setSpacing(8)

        sec_title = QLabel("폴더 감시 및 인쇄 설정")
        sec_title.setObjectName("SectionTitle")
        settings_layout.addWidget(sec_title)

        label_width = 92

        def _make_row_label(text: str, align_top: bool = False) -> QLabel:
            lbl = QLabel(text)
            lbl.setFixedWidth(label_width)
            if align_top:
                lbl.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            return lbl

        # 1행: 감시 폴더 (다중)
        row_folder = QHBoxLayout()
        row_folder.setSpacing(10)
        row_folder.addWidget(_make_row_label("감시 폴더\n(다중 선택)", align_top=True))

        folder_area = QHBoxLayout()
        folder_area.setSpacing(6)
        self._folder_list = QListWidget()
        self._folder_list.setObjectName("FolderList")
        self._folder_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._folder_list.setFixedHeight(74)
        folder_area.addWidget(self._folder_list, 1)

        folder_btns = QVBoxLayout()
        folder_btns.setContentsMargins(0, 0, 0, 0)
        folder_btns.setSpacing(6)
        self._folder_add_btn = QPushButton("폴더 추가")
        self._folder_add_btn.setFixedHeight(32)
        self._folder_add_btn.clicked.connect(self._add_watch_folder)
        self._folder_remove_btn = QPushButton("선택 삭제")
        self._folder_remove_btn.setFixedHeight(32)
        self._folder_remove_btn.clicked.connect(self._remove_selected_folders)
        folder_btns.addWidget(self._folder_add_btn)
        folder_btns.addWidget(self._folder_remove_btn)
        folder_btns.addStretch()
        folder_area.addLayout(folder_btns)
        row_folder.addLayout(folder_area, 1)
        settings_layout.addLayout(row_folder)

        # 2행: 출력 대상 확장자 그룹
        row_ext = QHBoxLayout()
        row_ext.setSpacing(10)
        row_ext.addWidget(_make_row_label("출력 확장자"))
        ext_box = QHBoxLayout()
        ext_box.setSpacing(14)
        for group_key, group_label, group_exts in FILE_EXTENSION_GROUPS:
            cb = QCheckBox(group_label)
            cb.setToolTip("지원 확장자: " + ", ".join(group_exts))
            self._file_group_checks[group_key] = cb
            ext_box.addWidget(cb)
        ext_box.addStretch()
        row_ext.addLayout(ext_box, 1)
        settings_layout.addLayout(row_ext)

        # 3행: 완료 말머리 + 일괄 변경
        row_prefix = QHBoxLayout()
        row_prefix.setSpacing(10)
        row_prefix.addWidget(_make_row_label("완료 말머리"))
        prefix_row = QHBoxLayout()
        prefix_row.setSpacing(6)
        self._prefix_edit = QLineEdit()
        self._prefix_edit.setPlaceholderText(f"예: {DEFAULT_PREFIX}")
        self._batch_prefix_btn = QPushButton("말머리 일괄 적용")
        self._batch_prefix_btn.setToolTip("등록된 감시 폴더에서 선택한 확장자의 미출력 파일에 인쇄 없이 완료 말머리를 일괄 적용합니다.")
        self._batch_prefix_btn.clicked.connect(self._batch_apply_prefix)
        prefix_row.addWidget(self._prefix_edit, 1)
        prefix_row.addWidget(self._batch_prefix_btn)
        row_prefix.addLayout(prefix_row, 1)
        settings_layout.addLayout(row_prefix)

        # 4행: 기존 파일 처리 방식
        row_mode = QHBoxLayout()
        row_mode.setSpacing(10)
        row_mode.addWidget(_make_row_label("기존 파일 처리", align_top=True))
        mode_box = QVBoxLayout()
        mode_box.setSpacing(4)
        self._existing_mode_group = QButtonGroup(self)
        self._radio_new_only = QRadioButton("감시 시작 이후 새로 들어오는 파일만 출력 (권장)")
        self._radio_include_existing = QRadioButton("감시 시작 시 말머리가 없는 기존 파일도 모두 출력")
        self._existing_mode_group.addButton(self._radio_new_only)
        self._existing_mode_group.addButton(self._radio_include_existing)
        mode_box.addWidget(self._radio_new_only)
        mode_box.addWidget(self._radio_include_existing)
        row_mode.addLayout(mode_box, 1)
        settings_layout.addLayout(row_mode)

        # 5행: 프린터 선택
        row_printer = QHBoxLayout()
        row_printer.setSpacing(10)
        row_printer.addWidget(_make_row_label("프린터"))
        printer_row = QHBoxLayout()
        printer_row.setSpacing(6)
        self._printer_combo = QComboBox()
        self._printer_refresh_btn = QPushButton("새로고침")
        self._printer_refresh_btn.clicked.connect(self._refresh_printers)
        printer_row.addWidget(self._printer_combo, 1)
        printer_row.addWidget(self._printer_refresh_btn)
        row_printer.addLayout(printer_row, 1)
        settings_layout.addLayout(row_printer)

        # 6행: 용지 크기 / 양면 / 색상
        row_opts = QHBoxLayout()
        row_opts.setSpacing(10)
        row_opts.addWidget(_make_row_label("인쇄 옵션"))
        opts_row = QHBoxLayout()
        opts_row.setSpacing(8)

        self._paper_combo = QComboBox()
        for val, label in PAPER_SIZE_OPTIONS:
            self._paper_combo.addItem(label, val)

        self._duplex_combo = QComboBox()
        for val, label in DUPLEX_OPTIONS:
            self._duplex_combo.addItem(label, val)

        self._color_combo = QComboBox()
        for val, label in COLOR_OPTIONS:
            self._color_combo.addItem(label, val)

        opts_row.addWidget(QLabel("용지:"))
        opts_row.addWidget(self._paper_combo, 1)
        opts_row.addWidget(QLabel("양면:"))
        opts_row.addWidget(self._duplex_combo, 1)
        opts_row.addWidget(QLabel("색상:"))
        opts_row.addWidget(self._color_combo, 1)
        row_opts.addLayout(opts_row, 1)
        settings_layout.addLayout(row_opts)

        # 즉시 출력 / 감시 시작·중지 버튼
        action_row = QHBoxLayout()
        action_row.setSpacing(8)
        action_row.addStretch()

        self._immediate_print_btn = QPushButton("파일 즉시 출력")
        self._immediate_print_btn.setObjectName("SecondaryActionButton")
        self._immediate_print_btn.setMinimumWidth(140)
        self._immediate_print_btn.clicked.connect(self._print_selected_pdfs_immediately)
        action_row.addWidget(self._immediate_print_btn)

        self._toggle_btn = QPushButton("감시 시작")
        self._toggle_btn.setObjectName("PrimaryButton")
        self._toggle_btn.setMinimumWidth(140)
        self._toggle_btn.clicked.connect(self._toggle_watching)
        action_row.addWidget(self._toggle_btn)

        settings_layout.addLayout(action_row)

        root.addWidget(settings_card)

        # 4) 실시간 작업 로그
        log_card = QFrame()
        log_card.setObjectName("Card")
        log_layout = QVBoxLayout(log_card)
        log_layout.setContentsMargins(14, 10, 14, 10)
        log_layout.setSpacing(6)

        log_header = QHBoxLayout()
        log_title = QLabel("작업 로그")
        log_title.setObjectName("SectionTitle")
        clear_log_btn = QPushButton("로그 지우기")
        clear_log_btn.setFixedHeight(24)
        clear_log_btn.clicked.connect(self._clear_logs)
        log_header.addWidget(log_title)
        log_header.addStretch()
        log_header.addWidget(clear_log_btn)
        log_layout.addLayout(log_header)

        self._log_view = QTextEdit()
        self._log_view.setObjectName("LogView")
        self._log_view.setReadOnly(True)
        self._log_view.setMinimumHeight(70)
        log_layout.addWidget(self._log_view, 1)
        root.addWidget(log_card, 1)

    def _apply_settings_to_ui(self) -> None:
        self._folder_list.clear()
        for folder in self._settings.watch_folders:
            if folder:
                self._folder_list.addItem(folder)

        active_groups = set(self._settings.enabled_file_groups or DEFAULT_FILE_GROUPS)
        for key, cb in self._file_group_checks.items():
            cb.setChecked(key in active_groups)

        self._prefix_edit.setText(self._settings.filename_prefix or DEFAULT_PREFIX)

        if self._settings.existing_file_mode == "include_existing":
            self._radio_include_existing.setChecked(True)
        else:
            self._radio_new_only.setChecked(True)

        self._select_combo_data(self._paper_combo, self._settings.paper_size)
        self._select_combo_data(self._duplex_combo, self._settings.duplex)
        self._select_combo_data(self._color_combo, self._settings.color)

    @staticmethod
    def _select_combo_data(combo: QComboBox, value: str) -> None:
        idx = combo.findData(value)
        if idx >= 0:
            combo.setCurrentIndex(idx)

    def _current_watch_folders(self) -> list[str]:
        return [
            self._folder_list.item(i).text().strip()
            for i in range(self._folder_list.count())
            if self._folder_list.item(i).text().strip()
        ]

    def _current_file_groups(self) -> list[str]:
        return [key for key, cb in self._file_group_checks.items() if cb.isChecked()]

    def _current_print_options(self) -> PrintOptions:
        return PrintOptions(
            printer_name=self._printer_combo.currentData() or "",
            paper_size=str(self._paper_combo.currentData() or "default"),
            duplex=str(self._duplex_combo.currentData() or "simplex"),
            color=str(self._color_combo.currentData() or "monochrome"),
        )

    def _collect_settings_from_ui(self) -> UserSettings:
        self._settings.watch_folders = self._current_watch_folders()
        selected_groups = self._current_file_groups()
        self._settings.enabled_file_groups = selected_groups if selected_groups else list(DEFAULT_FILE_GROUPS)
        self._settings.filename_prefix = self._prefix_edit.text().strip() or DEFAULT_PREFIX
        self._settings.existing_file_mode = (
            "include_existing" if self._radio_include_existing.isChecked() else "new_only"
        )
        opts = self._current_print_options()
        self._settings.printer_name = opts.printer_name
        self._settings.paper_size = opts.paper_size
        self._settings.duplex = opts.duplex
        self._settings.color = opts.color
        return self._settings

    def _set_inputs_enabled(self, enabled: bool) -> None:
        for widget in (
            self._folder_list,
            self._folder_add_btn,
            self._folder_remove_btn,
            *self._file_group_checks.values(),
            self._prefix_edit,
            self._batch_prefix_btn,
            self._radio_new_only,
            self._radio_include_existing,
            self._printer_combo,
            self._printer_refresh_btn,
            self._paper_combo,
            self._duplex_combo,
            self._color_combo,
        ):
            widget.setEnabled(enabled)

    # --- 오늘의 출력 요약 + 사용 팁 ---

    def _start_tip_timer(self) -> None:
        self._tip_timer = QTimer(self)
        self._tip_timer.setInterval(12000)
        self._tip_timer.timeout.connect(self._next_tip)
        self._tip_timer.start()

    def _next_tip(self) -> None:
        self._tip_index = (self._tip_index + 1) % len(USAGE_TIPS)
        self._update_stats_card()

    def _update_watcher_stats(self, printed_delta: int, pending_count: int, failed_delta: int) -> None:
        self._settings.ensure_today_stats()
        if printed_delta:
            self._settings.daily_printed_count += printed_delta
            save_settings(self._settings)
        self._watcher_pending_count = pending_count
        self._failed_count += failed_delta
        self._update_stats_card()

    def _update_manual_stats(self, printed_delta: int, remaining_pending: int, failed_delta: int) -> None:
        self._settings.ensure_today_stats()
        if printed_delta:
            self._settings.daily_printed_count += printed_delta
            save_settings(self._settings)
        self._manual_pending_count = remaining_pending
        self._failed_count += failed_delta
        self._update_stats_card()

    def _update_stats_card(self) -> None:
        self._settings.ensure_today_stats()
        printed = self._settings.daily_printed_count
        pending_total = self._watcher_pending_count + self._manual_pending_count
        self._stats_label.setText(
            f"오늘 출력 {printed}건 · 대기 {pending_total}건 · 실패 {self._failed_count}건"
        )
        tip = USAGE_TIPS[self._tip_index]
        self._tip_label.setText(f"TIP  {tip}")

    # --- 다중 감시 폴더 관리 ---

    def _add_watch_folder(self) -> None:
        existing = self._current_watch_folders()
        initial = existing[-1] if existing else str(Path.home())
        selected = QFileDialog.getExistingDirectory(self, "감시할 폴더 추가", initial)
        if not selected:
            return

        resolved_new = str(Path(selected).resolve())
        existing_resolved = {str(Path(p).resolve()) for p in existing}
        if resolved_new in existing_resolved:
            self._append_log("warning", f"이미 등록된 감시 폴더입니다: {selected}")
            return

        self._folder_list.addItem(selected)
        save_settings(self._collect_settings_from_ui())
        self._append_log("info", f"감시 폴더 추가됨: {selected}")

    def _remove_selected_folders(self) -> None:
        selected_items = self._folder_list.selectedItems()
        if not selected_items:
            return
        for item in selected_items:
            row = self._folder_list.row(item)
            removed = self._folder_list.takeItem(row)
            if removed:
                self._append_log("info", f"감시 폴더 제거됨: {removed.text()}")
        save_settings(self._collect_settings_from_ui())

    # --- 완료 말머리 일괄 적용 ---

    def _batch_apply_prefix(self) -> None:
        selected_groups = self._current_file_groups()
        if not selected_groups:
            QMessageBox.warning(self, "확장자 미선택", "대상 파일 확장자 그룹을 하나 이상 선택해 주세요.")
            return

        settings = self._collect_settings_from_ui()
        if not settings.watch_folders:
            QMessageBox.warning(self, "폴더 미지정", "말머리를 일괄 적용할 감시 폴더를 먼저 추가해 주세요.")
            return

        prefix = self._prefix_edit.text().strip()
        if not prefix:
            prefix = DEFAULT_PREFIX
            self._prefix_edit.setText(prefix)
            settings.filename_prefix = prefix

        valid_folders = [Path(f) for f in settings.watch_folders if Path(f).is_dir()]
        if not valid_folders:
            QMessageBox.warning(self, "폴더 오류", "유효한 감시 폴더가 없습니다.")
            return

        allowed_exts = resolve_enabled_extensions(selected_groups)
        target_count = sum(len(scan_unprinted_files(folder, prefix, allowed_exts)) for folder in valid_folders)
        if target_count == 0:
            QMessageBox.information(
                self,
                "말머리 일괄 적용",
                f"등록된 폴더에 '{prefix}' 말머리가 없는 대상 파일이 없습니다.",
            )
            return

        reply = QMessageBox.question(
            self,
            "말머리 일괄 적용 확인",
            (
                f"등록된 {len(valid_folders)}개 폴더의 미출력 파일 {target_count}건에\n"
                f"인쇄 없이 '{prefix}' 말머리를 일괄 적용하시겠습니까?"
            ),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        save_settings(settings)
        result = batch_rename_with_prefix(valid_folders, prefix, allowed_exts)

        for old_path, new_path in result.renamed:
            self._append_log(
                "success",
                f"[일괄 완료 변경] [{old_path.parent.name}] {old_path.name} → {new_path.name}",
            )
        for fail_path, reason in result.failed:
            self._append_log(
                "error",
                f"[일괄 변경 실패] [{fail_path.parent.name}] {fail_path.name}: {reason}",
            )

        self._append_log(
            "info",
            f"말머리 일괄 적용 완료 (성공 {len(result.renamed)}건, 실패 {len(result.failed)}건)",
        )
        QMessageBox.information(
            self,
            "말머리 일괄 적용 완료",
            f"총 {len(result.renamed)}건의 파일 이름을 변경했습니다." + (f"\n(실패 {len(result.failed)}건)" if result.failed else ""),
        )

    # --- 선택 파일 즉시 출력 ---

    @staticmethod
    def _build_file_dialog_filter() -> str:
        pdf_globs = " ".join(f"*{ext}" for ext in PDF_EXTENSIONS)
        img_globs = " ".join(f"*{ext}" for ext in IMAGE_EXTENSIONS)
        txt_globs = " ".join(f"*{ext}" for ext in TEXT_EXTENSIONS)
        all_globs = f"{pdf_globs} {img_globs} {txt_globs}"
        return (
            f"지원 파일 ({all_globs});;"
            f"PDF 파일 ({pdf_globs});;"
            f"이미지 파일 ({img_globs});;"
            f"텍스트·HTML 파일 ({txt_globs})"
        )

    def _print_selected_pdfs_immediately(self) -> None:
        folders = self._current_watch_folders()
        initial_dir = folders[0] if folders else str(Path.home())
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "즉시 출력할 파일 선택",
            initial_dir,
            self._build_file_dialog_filter(),
        )
        if not files:
            return

        file_paths = [Path(f) for f in files]
        settings = self._collect_settings_from_ui()
        save_settings(settings)

        self._immediate_print_btn.setEnabled(False)
        self._immediate_print_btn.setText("출력 중...")
        self._manual_pending_count = len(file_paths)
        self._update_stats_card()

        worker = ImmediatePrintWorker(file_paths, self._current_print_options(), parent=self)
        worker.log_emitted.connect(self._append_log)
        worker.stats_emitted.connect(self._update_manual_stats)
        worker.completed.connect(self._on_immediate_print_completed)
        self._track_worker(worker)
        worker.start()

    def _on_immediate_print_completed(self, success_count: int, fail_count: int) -> None:
        self._manual_pending_count = 0
        self._update_stats_card()
        self._immediate_print_btn.setEnabled(True)
        self._immediate_print_btn.setText("파일 즉시 출력")
        self._append_log(
            "info",
            f"즉시 출력 작업 종료 (성공 {success_count}건, 실패 {fail_count}건)",
        )

    # --- 폴더 감시 제어 ---

    def _toggle_watching(self) -> None:
        if self._watcher and self._watcher.is_running:
            self._stop_watching()
        else:
            self._start_watching()

    def _start_watching(self) -> None:
        selected_groups = self._current_file_groups()
        if not selected_groups:
            QMessageBox.warning(self, "확장자 미선택", "출력할 파일 확장자 그룹을 하나 이상 선택해 주세요.")
            return

        settings = self._collect_settings_from_ui()
        if not settings.watch_folders:
            QMessageBox.warning(self, "폴더 미지정", "감시할 폴더를 하나 이상 추가해 주세요.")
            return

        folder_paths: list[Path] = []
        missing: list[str] = []
        for raw_folder in settings.watch_folders:
            p = Path(raw_folder)
            if p.is_dir():
                folder_paths.append(p)
            else:
                missing.append(raw_folder)

        if missing:
            QMessageBox.warning(
                self,
                "폴더 오류",
                "존재하지 않는 폴더가 포함되어 있습니다:\n\n" + "\n".join(missing),
            )
            return

        if not self._prefix_edit.text().strip():
            self._prefix_edit.setText(DEFAULT_PREFIX)
            settings.filename_prefix = DEFAULT_PREFIX
            self._append_log(
                "warning",
                f"말머리가 비어 있어 중복 출력 방지를 위해 기본 말머리('{DEFAULT_PREFIX}')를 적용합니다.",
            )

        save_settings(settings)

        watch_config = WatchConfig(
            folders=tuple(folder_paths),
            prefix=settings.filename_prefix,
            existing_file_mode=settings.existing_file_mode,
            print_options=self._current_print_options(),
            allowed_extensions=resolve_enabled_extensions(selected_groups),
        )

        self._watcher = AutoPrintWatcher(
            config=watch_config,
            on_log=lambda level, msg: self.log_signal.emit(level, msg),
            on_stats=lambda p, q, f: self.stats_signal.emit(p, q, f),
        )
        try:
            self._watcher.start()
        except (OSError, ValueError) as exc:
            self._watcher = None
            QMessageBox.critical(self, "감시 시작 실패", str(exc))
            return

        self._set_inputs_enabled(False)
        self._toggle_btn.setText("감시 중지")
        self._toggle_btn.setObjectName("DangerButton")
        self._toggle_btn.style().unpolish(self._toggle_btn)
        self._toggle_btn.style().polish(self._toggle_btn)

        self._status_badge.setText(f"감시 중 ({len(folder_paths)}개 폴더)")
        self._status_badge.setObjectName("StatusRunning")
        self._status_badge.style().unpolish(self._status_badge)
        self._status_badge.style().polish(self._status_badge)

    def _stop_watching(self) -> None:
        if self._watcher:
            self._watcher.stop()
            self._watcher = None

        self._set_inputs_enabled(True)
        self._toggle_btn.setText("감시 시작")
        self._toggle_btn.setObjectName("PrimaryButton")
        self._toggle_btn.style().unpolish(self._toggle_btn)
        self._toggle_btn.style().polish(self._toggle_btn)

        self._status_badge.setText("대기 중")
        self._status_badge.setObjectName("StatusIdle")
        self._status_badge.style().unpolish(self._status_badge)
        self._status_badge.style().polish(self._status_badge)

    # --- 프린터 목록 비동기 조회 ---

    def _refresh_printers(self) -> None:
        self._printer_refresh_btn.setEnabled(False)
        worker = PrinterListWorker(self)
        worker.loaded.connect(self._on_printers_loaded)
        self._track_worker(worker)
        worker.start()

    def _on_printers_loaded(self, printers: list[str], default_printer: str) -> None:
        self._printer_refresh_btn.setEnabled(not (self._watcher and self._watcher.is_running))
        current_saved = self._printer_combo.currentData() or self._settings.printer_name

        self._printer_combo.clear()
        default_label = f"시스템 기본 프린터 ({default_printer})" if default_printer else "시스템 기본 프린터"
        self._printer_combo.addItem(default_label, "")
        for name in printers:
            self._printer_combo.addItem(name, name)

        if current_saved:
            self._select_combo_data(self._printer_combo, current_saved)
        elif default_printer:
            self._select_combo_data(self._printer_combo, default_printer)

        if printers:
            self._append_log("info", f"프린터 {len(printers)}대를 불러왔습니다.")
        else:
            self._append_log("warning", "설치된 프린터를 찾지 못했습니다. 시스템 기본 프린터로 설정됩니다.")

    # --- 오토곰 공개 API 연동 (백그라운드) ---

    def _track_worker(self, worker) -> None:
        self._workers.append(worker)
        worker.finished.connect(lambda: self._workers.remove(worker) if worker in self._workers else None)

    def _send_startup_telemetry(self) -> None:
        if self._settings.install_telemetry_sent:
            return
        worker = TelemetryWorker(self._api_client, self)
        worker.sent.connect(self._on_startup_telemetry_sent)
        self._track_worker(worker)
        worker.start()

    def _on_startup_telemetry_sent(self, ok: bool) -> None:
        if ok and not self._settings.install_telemetry_sent:
            self._settings.install_telemetry_sent = True
            save_settings(self._settings)

    def _check_updates(self, is_manual: bool = False) -> None:
        if is_manual:
            self._update_btn.setEnabled(False)
            self._update_btn.setText("확인 중...")
        worker = UpdateCheckWorker(self._api_client, is_manual=is_manual, parent=self)
        worker.finished_check.connect(self._on_update_checked)
        self._track_worker(worker)
        worker.start()

    def _on_update_checked(self, info: UpdateInfo | None, is_manual: bool) -> None:
        if is_manual:
            self._update_btn.setEnabled(True)
            self._update_btn.setText("업데이트 확인")

        if info is None or not info.ok:
            if is_manual:
                QMessageBox.information(
                    self,
                    "업데이트 확인",
                    "현재 업데이트 서버에 연결할 수 없습니다.\n잠시 후 다시 시도해 주세요.",
                )
            return

        if info.has_update:
            self._prompt_update_action(info)
        elif is_manual:
            QMessageBox.information(
                self,
                "업데이트 확인",
                f"현재 최신 버전(v{APP_VERSION})을 사용 중입니다.",
            )

    def _prompt_update_action(self, info: UpdateInfo) -> None:
        notes = info.release_notes.strip() or "세부 변경 이력이 없습니다."
        size_text = format_file_size(info.file_size)
        size_line = f"파일 크기: {size_text}\n" if size_text else ""
        can_auto_update = is_frozen_app() and bool(info.download_url)

        msg = (
            f"새 버전이 출시되었습니다.\n\n"
            f"현재 버전: v{APP_VERSION}\n"
            f"최신 버전: v{info.latest_version}\n"
            f"{size_line}\n"
            f"[변경 이력]\n{notes}"
        )

        if can_auto_update:
            box = QMessageBox(self)
            box.setIcon(QMessageBox.Icon.Information)
            box.setWindowTitle("새 버전 안내")
            box.setText(msg + "\n\n지금 자동으로 다운로드해 업데이트하고 재시작할까요?")
            auto_btn = box.addButton("지금 자동 업데이트", QMessageBox.ButtonRole.AcceptRole)
            browser_btn = box.addButton("브라우저에서 열기", QMessageBox.ButtonRole.ActionRole)
            box.addButton("나중에", QMessageBox.ButtonRole.RejectRole)
            box.setDefaultButton(auto_btn)
            box.exec()

            clicked = box.clickedButton()
            if clicked == auto_btn:
                self._start_auto_update(info)
            elif clicked == browser_btn:
                webbrowser.open(info.download_url or info.github_url or API_BASE_URL)
            return

        reply = QMessageBox.question(
            self,
            "새 버전 안내",
            msg + "\n\n다운로드 페이지를 여시겠습니까?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply == QMessageBox.StandardButton.Yes:
            target_url = info.download_url or info.github_url or API_BASE_URL
            webbrowser.open(target_url)

    def _start_auto_update(self, info: UpdateInfo) -> None:
        if self._update_download_worker is not None and self._update_download_worker.isRunning():
            return

        self._pending_update_info = info
        self._update_btn.setEnabled(False)
        self._update_btn.setText("업데이트 중...")
        self._append_log("info", f"v{info.latest_version} 자동 업데이트 다운로드를 시작합니다.")

        dialog = QProgressDialog(f"v{info.latest_version} 업데이트 다운로드 중...", "취소", 0, 100, self)
        dialog.setWindowTitle("자동 업데이트")
        dialog.setWindowModality(Qt.WindowModality.WindowModal)
        dialog.setMinimumDuration(0)
        dialog.setAutoClose(False)
        dialog.setAutoReset(False)
        dialog.setValue(0)
        self._update_progress_dialog = dialog

        worker = UpdateDownloadWorker(self._api_client, info, parent=self)
        self._update_download_worker = worker
        worker.progress_changed.connect(self._on_update_download_progress)
        worker.completed.connect(self._on_update_download_completed)
        worker.failed.connect(self._on_update_download_failed)
        worker.cancelled.connect(self._on_update_download_cancelled)
        dialog.canceled.connect(worker.request_cancel)
        self._track_worker(worker)
        worker.start()

    def _close_update_progress(self) -> None:
        if self._update_progress_dialog is not None:
            self._update_progress_dialog.close()
            self._update_progress_dialog.deleteLater()
            self._update_progress_dialog = None
        self._update_download_worker = None
        self._update_btn.setEnabled(True)
        self._update_btn.setText("업데이트 확인")

    def _on_update_download_progress(self, downloaded: int, total: int) -> None:
        dialog = self._update_progress_dialog
        if dialog is None:
            return
        if total > 0:
            percent = min(100, int((downloaded * 100) / total))
            if dialog.maximum() != 100:
                dialog.setRange(0, 100)
            dialog.setValue(percent)
            dialog.setLabelText(
                f"업데이트 다운로드 중... {percent}% ({format_file_size(downloaded)} / {format_file_size(total)})"
            )
        else:
            if dialog.maximum() != 0:
                dialog.setRange(0, 0)
            dialog.setLabelText(f"업데이트 다운로드 중... ({format_file_size(downloaded)})")

    def _on_update_download_cancelled(self) -> None:
        self._close_update_progress()
        self._append_log("warning", "자동 업데이트가 취소되었습니다.")

    def _on_update_download_failed(self, error_msg: str) -> None:
        info = self._pending_update_info
        self._close_update_progress()
        self._append_log("error", f"자동 업데이트 실패: {error_msg}")
        reply = QMessageBox.warning(
            self,
            "자동 업데이트 실패",
            f"자동 업데이트를 완료하지 못했습니다.\n\n사유: {error_msg}\n\n브라우저에서 직접 다운로드하시겠습니까?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply == QMessageBox.StandardButton.Yes and info is not None:
            webbrowser.open(info.download_url or info.github_url or API_BASE_URL)

    def _on_update_download_completed(self, prepared: PreparedUpdate) -> None:
        info = self._pending_update_info
        self._close_update_progress()
        self._append_log("success", f"v{prepared.version} 다운로드 및 검증 완료. 앱을 재시작해 적용합니다.")

        try:
            self._collect_settings_from_ui()
            save_settings(self._settings)
            if self._watcher and self._watcher.is_running:
                self._watcher.stop()
                self._watcher = None
            launch_updater(prepared)
        except (UpdateError, OSError) as exc:
            self._append_log("error", f"업데이트 적용 시작 실패: {exc}")
            reply = QMessageBox.warning(
                self,
                "업데이트 적용 실패",
                f"업데이트 적용을 시작하지 못했습니다.\n\n사유: {exc}\n\n브라우저에서 직접 다운로드하시겠습니까?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Yes and info is not None:
                webbrowser.open(info.download_url or info.github_url or API_BASE_URL)
            return

        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _load_affiliate_banner(self) -> None:
        worker = AffiliateWorker(self._api_client, self)
        worker.loaded.connect(self._on_affiliate_loaded)
        self._track_worker(worker)
        worker.start()

    def _on_affiliate_loaded(self, item: AffiliateItem | None, image_bytes: bytes | None) -> None:
        if item is None:
            self._show_fallback_banner()
            return

        self._banner_url = item.link_url
        self._banner_badge.setText(item.platform_name or item.platform or "추천")
        self._banner_title.setText(item.title)
        self._banner_sub.setText("클릭하여 상품 자세히 보기 →")

        if image_bytes:
            pixmap = QPixmap()
            if pixmap.loadFromData(image_bytes):
                scaled = pixmap.scaled(
                    64,
                    64,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self._banner_thumb.setPixmap(scaled)
                self._banner_thumb.setVisible(True)
            else:
                self._banner_thumb.setPixmap(QPixmap())
                self._banner_thumb.setVisible(False)
        else:
            self._banner_thumb.setPixmap(QPixmap())
            self._banner_thumb.setVisible(False)

        # 서버가 내려준 disclosure_message 원문 그대로 표시 (하드코딩 금지)
        if item.disclosure_message:
            self._disclosure_label.setText(item.disclosure_message)
            self._disclosure_label.setVisible(True)
        else:
            self._disclosure_label.setText("")
            self._disclosure_label.setVisible(False)
        self._support_note_label.setVisible(True)

    def _show_fallback_banner(self) -> None:
        """어필리에이트 API 미응답 또는 item=null 시 AUTOGOM 사이트 안내 문구만 표시합니다."""
        self._banner_url = API_BASE_URL
        self._banner_thumb.setPixmap(QPixmap())
        self._banner_thumb.setText("")
        self._banner_thumb.setVisible(False)
        self._banner_badge.setText("AUTOGOM")
        self._banner_title.setText("AUTOGOM - 혁신적인 프로그램을 만나보세요")
        self._banner_sub.setText(
            f"업무 효율을 높여주는 다양한 자동화·웹 기반 도구들을 제공합니다 ({API_BASE_URL} →)"
        )
        self._disclosure_label.setText("")
        self._disclosure_label.setVisible(False)
        self._support_note_label.setVisible(False)

    def _open_banner_url(self) -> None:
        if self._banner_url:
            webbrowser.open(self._banner_url)

    # --- 로그 출력 ---

    def _append_log(self, level: str, message: str) -> None:
        timestamp = datetime.now().strftime("%H:%M:%S")
        color_map = {
            "info": QColor("#d1d5db"),
            "success": QColor("#4ade80"),
            "warning": QColor("#fbbf24"),
            "error": QColor("#f87171"),
        }
        self._log_view.setTextColor(color_map.get(level, QColor("#e5e7eb")))
        self._log_view.append(f"[{timestamp}] {message}")
        self._log_view.moveCursor(QTextCursor.MoveOperation.End)

    def _clear_logs(self) -> None:
        self._log_view.clear()

    # --- 종료 처리 ---

    def closeEvent(self, event) -> None:  # noqa: N802
        self._collect_settings_from_ui()
        save_settings(self._settings)
        if self._update_download_worker and self._update_download_worker.isRunning():
            self._update_download_worker.request_cancel()
        if self._watcher and self._watcher.is_running:
            self._watcher.stop()
        for worker in list(self._workers):
            if hasattr(worker, "wait"):
                worker.wait(1000)
        super().closeEvent(event)
