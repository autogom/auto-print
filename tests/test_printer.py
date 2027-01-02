"""크로스플랫폼 인쇄 명령어 구성 및 다중 확장자 라우팅 단위 테스트."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from auto_print.printer import (  # noqa: E402
    PrintError,
    PrintOptions,
    build_macos_lp_command,
    build_windows_sumatra_command,
    parse_cups_printers_from_e,
    parse_cups_printers_from_v,
    print_file,
    read_text_with_fallback,
)


class TestPrinterCommands(unittest.TestCase):
    def test_macos_lp_command_with_all_options(self) -> None:
        pdf = Path("/tmp/sample.pdf")
        opts = PrintOptions(
            printer_name="Office_Laser",
            paper_size="A4",
            duplex="duplexlong",
            color="monochrome",
        )
        cmd = build_macos_lp_command(pdf, opts)
        self.assertEqual(
            cmd,
            [
                "lp",
                "-d",
                "Office_Laser",
                "-o",
                "media=A4",
                "-o",
                "sides=two-sided-long-edge",
                "-o",
                "ColorModel=Gray",
                "/tmp/sample.pdf",
            ],
        )

    def test_windows_sumatra_command_with_all_options(self) -> None:
        pdf = Path("C:/docs/sample.pdf")
        sumatra = Path("C:/app/resources/bin/SumatraPDF.exe")
        opts = PrintOptions(
            printer_name="Samsung M2020",
            paper_size="A4",
            duplex="duplexshort",
            color="color",
        )
        cmd = build_windows_sumatra_command(pdf, opts, sumatra)
        self.assertEqual(
            cmd,
            [
                str(sumatra),
                "-print-to",
                "Samsung M2020",
                "-print-settings",
                "paper=A4,duplexshort,color",
                "-silent",
                str(pdf),
            ],
        )

    def test_windows_sumatra_default_printer_and_paper(self) -> None:
        pdf = Path("C:/docs/sample.pdf")
        sumatra = Path("C:/app/SumatraPDF.exe")
        opts = PrintOptions(
            printer_name="",
            paper_size="default",
            duplex="simplex",
            color="monochrome",
        )
        cmd = build_windows_sumatra_command(pdf, opts, sumatra)
        self.assertEqual(
            cmd,
            [
                str(sumatra),
                "-print-to-default",
                "-print-settings",
                "simplex,monochrome",
                "-silent",
                str(pdf),
            ],
        )

    def test_parse_cups_printers_korean_and_english(self) -> None:
        ko_output = (
            "Brother_HL_L2360D_series의 장치: dnssd://Brother.local/\n"
            "Canon_MF645C에 대한 장치: ipp://192.0.2.10/ipp/print\n"
        )
        self.assertEqual(
            parse_cups_printers_from_v(ko_output),
            ["Brother_HL_L2360D_series", "Canon_MF645C"],
        )

        en_output = "device for Office_Laser: usb://HP/LaserJet\n"
        self.assertEqual(
            parse_cups_printers_from_v(en_output),
            ["Office_Laser"],
        )

        e_output = "Brother_HL_L2360D_series\nCanon_MF645C\n"
        self.assertEqual(
            parse_cups_printers_from_e(e_output),
            ["Brother_HL_L2360D_series", "Canon_MF645C"],
        )

    def test_read_text_with_fallback_utf8_and_cp949(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            utf8_file = Path(tmp) / "utf8.txt"
            utf8_file.write_text("안녕하세요 Auto Print", encoding="utf-8")
            self.assertEqual(read_text_with_fallback(utf8_file), "안녕하세요 Auto Print")

            cp949_file = Path(tmp) / "cp949.txt"
            cp949_file.write_bytes("한글 테스트".encode("cp949"))
            self.assertEqual(read_text_with_fallback(cp949_file), "한글 테스트")

    def test_print_file_routes_by_extension(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            opts = PrintOptions()
            pdf = Path(tmp) / "doc.pdf"
            pdf.write_bytes(b"%PDF-1.4")
            png = Path(tmp) / "img.png"
            png.write_bytes(b"\x89PNG\r\n\x1a\n")
            txt = Path(tmp) / "memo.txt"
            txt.write_text("hello", encoding="utf-8")
            unsupported = Path(tmp) / "data.zip"
            unsupported.write_bytes(b"PK\x03\x04")

            with patch("auto_print.printer.print_pdf") as mock_pdf:
                print_file(pdf, opts)
                mock_pdf.assert_called_once()

            with patch("auto_print.printer._run_on_qt_main_thread") as mock_qt:
                print_file(png, opts)
                print_file(txt, opts)
                self.assertEqual(mock_qt.call_count, 2)

            with self.assertRaises(PrintError):
                print_file(unsupported, opts)


if __name__ == "__main__":
    unittest.main()
