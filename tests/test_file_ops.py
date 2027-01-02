"""파일 필터링, 안정화 대기, 말머리 변경 및 충돌 방지 단위 테스트."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from auto_print.file_ops import (  # noqa: E402
    batch_rename_with_prefix,
    build_prefixed_path,
    has_filename_prefix,
    is_pdf_file,
    is_supported_file,
    rename_with_prefix,
    scan_unprinted_files,
    scan_unprinted_pdfs,
    wait_until_file_ready,
)


class TestFileOps(unittest.TestCase):
    def test_is_pdf_file(self) -> None:
        self.assertTrue(is_pdf_file(Path("invoice.pdf")))
        self.assertTrue(is_pdf_file(Path("REPORT.PDF")))
        self.assertFalse(is_pdf_file(Path("image.png")))
        self.assertFalse(is_pdf_file(Path(".hidden.pdf")))
        self.assertFalse(is_pdf_file(Path("~$temp.pdf")))

    def test_has_filename_prefix(self) -> None:
        import unicodedata

        self.assertTrue(has_filename_prefix(Path("[출력완료]_doc.pdf"), "[출력완료]_"))
        # macOS NFD 파일명 vs NFC 말머리 비교
        nfd_name = unicodedata.normalize("NFD", "[출력완료]_문서.pdf")
        nfc_prefix = unicodedata.normalize("NFC", "[출력완료]_")
        self.assertTrue(has_filename_prefix(Path(nfd_name), nfc_prefix))
        self.assertFalse(has_filename_prefix(Path("doc.pdf"), "[출력완료]_"))
        self.assertFalse(has_filename_prefix(Path("doc.pdf"), ""))

    def test_rename_with_prefix_and_collision_numbering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            prefix = "[완료]"

            first = folder / "문서.pdf"
            first.write_bytes(b"%PDF-1.4 test")
            renamed1 = rename_with_prefix(first, prefix)
            self.assertEqual(renamed1.name, "[완료]문서.pdf")
            self.assertTrue(renamed1.exists())

            # 같은 이름의 새 파일이 다시 들어오면 (1) 번호가 붙어야 함
            second = folder / "문서.pdf"
            second.write_bytes(b"%PDF-1.4 test 2")
            renamed2 = rename_with_prefix(second, prefix)
            self.assertEqual(renamed2.name, "[완료]문서 (1).pdf")
            self.assertTrue(renamed2.exists())

            # 세 번째 동일 이름 파일 → (2)
            third = folder / "문서.pdf"
            third.write_bytes(b"%PDF-1.4 test 3")
            expected3 = build_prefixed_path(third, prefix)
            self.assertEqual(expected3.name, "[완료]문서 (2).pdf")

    def test_scan_unprinted_pdfs(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "a.pdf").write_bytes(b"%PDF-1.4 a")
            (folder / "[완료]b.pdf").write_bytes(b"%PDF-1.4 b")
            (folder / "note.txt").write_text("hello", encoding="utf-8")
            (folder / "c.PDF").write_bytes(b"%PDF-1.4 c")

            found = scan_unprinted_pdfs(folder, "[완료]")
            names = [p.name for p in found]
            self.assertEqual(set(names), {"a.pdf", "c.PDF"})

    def test_wait_until_file_ready(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "ready.pdf"
            pdf.write_bytes(b"%PDF-1.4 content")
            ready = wait_until_file_ready(
                pdf,
                stability_seconds=0.1,
                poll_interval=0.05,
                max_wait_seconds=2.0,
            )
            self.assertTrue(ready)


    def test_batch_rename_with_prefix_across_multiple_folders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp1, tempfile.TemporaryDirectory() as tmp2:
            f1 = Path(tmp1)
            f2 = Path(tmp2)
            (f1 / "doc1.pdf").write_bytes(b"%PDF-1.4 1")
            (f1 / "[완료]_done.pdf").write_bytes(b"%PDF-1.4 done")
            (f1 / "memo.txt").write_text("ignore", encoding="utf-8")
            (f2 / "doc2.pdf").write_bytes(b"%PDF-1.4 2")
            (f2 / "[완료]_doc2.pdf").write_bytes(b"%PDF-1.4 existing")

            result = batch_rename_with_prefix([f1, f2], "[완료]_")
            self.assertEqual(len(result.failed), 0)
            self.assertEqual(len(result.renamed), 2)
            self.assertTrue((f1 / "[완료]_doc1.pdf").exists())
            self.assertTrue((f2 / "[완료]_doc2 (1).pdf").exists())

    def test_is_supported_file_and_scan_multi_extensions(self) -> None:
        exts = (".pdf", ".png", ".jpg", ".txt", ".html")
        self.assertTrue(is_supported_file(Path("photo.JPG"), exts))
        self.assertTrue(is_supported_file(Path("memo.txt"), exts))
        self.assertFalse(is_supported_file(Path("archive.zip"), exts))
        self.assertFalse(is_supported_file(Path(".hidden.png"), exts))
        self.assertFalse(is_supported_file(Path("~$temp.txt"), exts))

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "a.pdf").write_bytes(b"%PDF-1.4 a")
            (folder / "b.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (folder / "c.txt").write_text("hello", encoding="utf-8")
            (folder / "[완료]_d.jpg").write_bytes(b"\xff\xd8\xff")
            (folder / "skip.zip").write_bytes(b"PK\x03\x04")

            found = scan_unprinted_files(folder, "[완료]_", exts)
            self.assertEqual({p.name for p in found}, {"a.pdf", "b.png", "c.txt"})


if __name__ == "__main__":
    unittest.main()
