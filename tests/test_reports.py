from pathlib import Path
from tempfile import TemporaryDirectory
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage
from openpyxl import load_workbook
from parsis7 import reports
from parsis7.core import Store


class ExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_selected_unit_reports_and_export(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            db = Store(root / "test.sqlite3")
            a = db.save_unit(number="=A1")
            db.save_unit(number="2")
            db.issue("1403-01", 100)
            db.receipt(a, "1403-01", 40, "2024-03-21")
            report = reports.make_report(db, "1403-01", "unit", a)
            self.assertEqual(len(report.rows), 1)
            self.assertEqual(report.rows[0][0], "=A1")
            self.assertEqual(report.rows[0][5], 60)
            for ext in ["xlsx", "pdf", "png"]:
                path = root / ("report." + ext)
                reports.export_report(report, path)
                self.assertGreater(path.stat().st_size, 100)
            with (root / "report.pdf").open("rb") as pdf:
                self.assertEqual(pdf.read(4), b"%PDF")
            self.assertFalse(QImage(str(root / "report.png")).isNull())
            book = load_workbook(root / "report.xlsx")
            try:
                ws = book.active
                self.assertTrue(ws.sheet_view.rightToLeft)
                self.assertEqual(ws["A4"].data_type, "s")
                self.assertEqual(ws["A4"].value, "=A1")
                self.assertEqual(ws["F4"].value, 60)
            finally:
                book.close()
