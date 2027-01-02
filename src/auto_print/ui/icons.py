"""Auto Print 커스텀 벡터 앱 아이콘 생성기 (런타임 QIcon + Windows .ico / macOS .icns 빌드 지원)."""

from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

ICON_SIZES: tuple[int, ...] = (16, 20, 24, 32, 48, 64, 128, 256)


def render_app_icon_pixmap(size: int = 256) -> QPixmap:
    """지정된 픽셀 크기의 Auto Print 벡터 아이콘 QPixmap을 렌더링합니다."""
    px = max(16, int(size))
    pixmap = QPixmap(px, px)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

    # 100x100 정규화 좌표계로 스케일링하여 모든 해상도에서 동일한 비율 유지
    scale = px / 100.0
    painter.scale(scale, scale)

    # 1) 둥근 사각형(스쿼클) 그라데이션 배경
    bg_rect = QRectF(4.0, 4.0, 92.0, 92.0)
    bg_path = QPainterPath()
    bg_path.addRoundedRect(bg_rect, 22.0, 22.0)

    grad = QLinearGradient(10.0, 6.0, 90.0, 96.0)
    grad.setColorAt(0.0, QColor("#3b82f6"))
    grad.setColorAt(0.55, QColor("#2563eb"))
    grad.setColorAt(1.0, QColor("#1d4ed8"))
    painter.fillPath(bg_path, grad)

    # 은은한 상단 하이라이트 테두리
    painter.setPen(QPen(QColor(255, 255, 255, 55), 1.6))
    painter.drawPath(bg_path)

    # 2) 프린터 상단 용지(들어가는 종이)
    top_paper = QPainterPath()
    top_paper.addRoundedRect(QRectF(30.0, 17.0, 40.0, 18.0), 4.5, 4.5)
    painter.fillPath(top_paper, QColor("#dbeafe"))

    # 3) 프린터 본체 (약간의 그림자 + 깔끔한 흰색 바디)
    shadow_path = QPainterPath()
    shadow_path.addRoundedRect(QRectF(17.0, 33.5, 66.0, 33.0), 9.5, 9.5)
    painter.fillPath(shadow_path, QColor(15, 23, 42, 48))

    body_path = QPainterPath()
    body_path.addRoundedRect(QRectF(17.0, 31.0, 66.0, 32.0), 9.5, 9.5)
    painter.fillPath(body_path, QColor("#ffffff"))

    # 프린터 전면 슬롯(어두운 남색 띠)
    slot_path = QPainterPath()
    slot_path.addRoundedRect(QRectF(25.0, 51.0, 50.0, 6.5), 3.0, 3.0)
    painter.fillPath(slot_path, QColor("#1e3a8a"))

    # 프린터 상태 LED 점 (우측 상단)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#38bdf8"))
    painter.drawEllipse(QPointF(72.5, 40.0), 3.1, 3.1)
    painter.setBrush(QColor("#93c5fd"))
    painter.drawEllipse(QPointF(63.5, 40.0), 2.2, 2.2)

    # 4) 출력되어 나오는 PDF 문서 시트
    out_shadow = QPainterPath()
    out_shadow.addRoundedRect(QRectF(29.0, 55.5, 42.0, 29.0), 4.5, 4.5)
    painter.fillPath(out_shadow, QColor(15, 23, 42, 42))

    out_paper = QPainterPath()
    out_paper.addRoundedRect(QRectF(29.0, 53.5, 42.0, 28.5), 4.5, 4.5)
    painter.fillPath(out_paper, QColor("#f8fafc"))
    painter.setPen(QPen(QColor("#bfdbfe"), 1.3))
    painter.drawPath(out_paper)

    # 문서 내부 텍스트 라인
    line_pen = QPen(QColor("#60a5fa"), 2.8, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    painter.setPen(line_pen)
    painter.drawLine(QPointF(36.0, 62.5), QPointF(61.0, 62.5))
    painter.drawLine(QPointF(36.0, 69.5), QPointF(56.0, 69.5))
    painter.drawLine(QPointF(36.0, 76.0), QPointF(49.0, 76.0))

    # 5) 우측 하단 자동 완료 체크 배지 (에메랄드 그린)
    badge_center = QPointF(75.0, 75.0)
    badge_radius = 15.0

    # 흰색 외곽 링으로 배경과 깔끔하게 분리
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#ffffff"))
    painter.drawEllipse(badge_center, badge_radius + 2.6, badge_radius + 2.6)

    badge_grad = QLinearGradient(62.0, 62.0, 88.0, 88.0)
    badge_grad.setColorAt(0.0, QColor("#34d399"))
    badge_grad.setColorAt(1.0, QColor("#059669"))
    painter.setBrush(badge_grad)
    painter.drawEllipse(badge_center, badge_radius, badge_radius)

    # 흰색 체크마크
    check_pen = QPen(QColor("#ffffff"), 3.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(check_pen)
    check_path = QPainterPath()
    check_path.moveTo(68.2, 75.2)
    check_path.lineTo(73.0, 80.2)
    check_path.lineTo(82.4, 70.0)
    painter.drawPath(check_path)

    painter.end()
    return pixmap


def create_app_icon() -> QIcon:
    """모든 창·작업표시줄·다이얼로그에서 선명하게 표시되는 다중 해상도 QIcon을 생성합니다."""
    icon = QIcon()
    for sz in ICON_SIZES:
        icon.addPixmap(render_app_icon_pixmap(sz))
    return icon


def _pixmap_to_png_bytes(pixmap: QPixmap) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    pixmap.save(buf, "PNG")
    buf.close()
    return bytes(ba)


def write_ico_file(output_path: Path, sizes: tuple[int, ...] = (16, 24, 32, 48, 64, 128, 256)) -> Path:
    """외부 이미지 라이브러리 없이 PNG-in-ICO 포맷으로 다중 해상도 .ico 파일을 생성합니다."""
    images: list[tuple[int, bytes]] = []
    for sz in sizes:
        png_bytes = _pixmap_to_png_bytes(render_app_icon_pixmap(sz))
        images.append((sz, png_bytes))

    count = len(images)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    entries = bytearray()
    payload = bytearray()

    for sz, png_bytes in images:
        dim = 0 if sz >= 256 else sz
        entries.extend(
            struct.pack(
                "<BBBBHHII",
                dim,
                dim,
                0,
                0,
                1,
                32,
                len(png_bytes),
                offset,
            )
        )
        payload.extend(png_bytes)
        offset += len(png_bytes)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(header + bytes(entries) + bytes(payload))
    return output_path


def write_icns_file(output_path: Path) -> Path | None:
    """macOS에서 iconutil을 사용해 .icns 번들 아이콘을 생성합니다."""
    if sys.platform != "darwin" or not shutil.which("iconutil"):
        return None

    iconset_dir = output_path.parent / "app_icon.iconset"
    if iconset_dir.exists():
        shutil.rmtree(iconset_dir)
    iconset_dir.mkdir(parents=True, exist_ok=True)

    iconset_specs = [
        (16, "icon_16x16.png"),
        (32, "icon_16x16@2x.png"),
        (32, "icon_32x32.png"),
        (64, "icon_32x32@2x.png"),
        (128, "icon_128x128.png"),
        (256, "icon_128x128@2x.png"),
        (256, "icon_256x256.png"),
        (512, "icon_256x256@2x.png"),
        (512, "icon_512x512.png"),
        (1024, "icon_512x512@2x.png"),
    ]
    try:
        for sz, fname in iconset_specs:
            (iconset_dir / fname).write_bytes(_pixmap_to_png_bytes(render_app_icon_pixmap(sz)))
        res = subprocess.run(
            ["iconutil", "-c", "icns", str(iconset_dir), "-o", str(output_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        return output_path if res.returncode == 0 and output_path.is_file() else None
    finally:
        shutil.rmtree(iconset_dir, ignore_errors=True)


def generate_build_icons(output_dir: Path) -> tuple[Path, Path | None]:
    """빌드 스크립트용 .ico(Windows), .png, .icns(macOS) 아이콘 파일을 생성합니다."""
    from PySide6.QtGui import QGuiApplication

    created_app = False
    if QGuiApplication.instance() is None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        _app = QGuiApplication([])
        created_app = True

    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        png_path = output_dir / "app_icon.png"
        png_path.write_bytes(_pixmap_to_png_bytes(render_app_icon_pixmap(512)))

        ico_path = write_ico_file(output_dir / "app_icon.ico")
        icns_path = write_icns_file(output_dir / "app_icon.icns")
        return ico_path, icns_path
    finally:
        if created_app:
            app = QGuiApplication.instance()
            if app is not None:
                app.quit()
