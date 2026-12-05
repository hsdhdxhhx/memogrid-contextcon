"""Tests for the pure-Python PDF presentation generator."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from memogrid.benchmark import BenchmarkRunner
from memogrid.meko_client import MekoConfig
from memogrid.presentation import generate_presentation_pdf


class TestPresentationPDF(unittest.TestCase):
    def test_generates_valid_8_slide_pdf(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            cfg = MekoConfig(
                mode="local",
                datapack_id="pdf-test-dp",
                local_db_path=":memory:",
            )
            report = BenchmarkRunner(config=cfg).run()
            pdf_path = generate_presentation_pdf(
                report.to_dict(), tmp_path / "MemoGrid_Presentation.pdf"
            )
            self.assertTrue(pdf_path.is_file())
            raw = pdf_path.read_bytes()
            self.assertTrue(raw.startswith(b"%PDF-1.4"))
            self.assertIn(b"%%EOF", raw[-32:])
            self.assertIn(b"/Count 8", raw)
            self.assertIn(b"MemoGrid", raw)


if __name__ == "__main__":
    unittest.main()
