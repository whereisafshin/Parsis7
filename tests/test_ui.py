from pathlib import Path
from tempfile import TemporaryDirectory
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication, QPushButton
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from parsis7.core import Store
from parsis7.ui import Window


class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_navigation_and_accounting_from_real_widgets(self):
        with TemporaryDirectory() as folder:
            db = Store(Path(folder) / "ui.sqlite3")
            window = Window(db)
            try:
                window.show()
                for key in (
                    "units",
                    "income",
                    "expenses",
                    "reports",
                    "settings",
                    "dashboard",
                ):
                    QTest.mouseClick(window.nav_buttons[key], Qt.MouseButton.LeftButton)
                    self.assertEqual(window.page, key)
                db.save_unit(number="3", people=2, area=9000)
                db.issue(window.period, 500000)
                window.go("income")
                self.assertEqual(window.grid.item(0, 0).text(), "۳")
                self.assertEqual(window.grid.item(0, 3).text(), "۵۰۰٬۰۰۰")
                self.assertFalse(window.grab().isNull())
            finally:
                window.close()

    def test_save_from_actual_unit_charge_receipt_and_expense_forms(self):
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QDialog, QLineEdit

        with TemporaryDirectory() as folder:
            db = Store(Path(folder) / "form.sqlite3")
            win = Window(db)

            def fill(dialog: QDialog, fields: dict[int, str]) -> None:
                ed = dialog.findChildren(QLineEdit)
                for i, value in fields.items():
                    ed[i].setText(value)
                next(
                    b for b in dialog.findChildren(QPushButton) if b.text() == "ذخیره"
                ).click()

            def completed(action, fields):
                failure = []

                def drive():
                    dialog = self.app.activeModalWidget()
                    try:
                        self.assertIsInstance(dialog, QDialog)
                        fill(dialog, fields)
                        if dialog.isVisible():
                            dialog.reject()
                            self.fail("Valid form values did not save.")
                    except BaseException as exc:
                        failure.append(exc)
                        if isinstance(dialog, QDialog):
                            dialog.reject()

                QTimer.singleShot(40, drive)
                action()
                if failure:
                    raise failure[0]

            try:
                win.show()
                completed(win.unit_form, {0: "۵", 2: "۸۸", 3: "۳", 4: "مالک آزمایشی"})
                self.assertEqual(db.units()[0]["number"], "5")
                completed(win.issue_form, {1: "۵۰۰٬۰۰۰"})
                completed(win.receipt_form, {1: "۲۰۰٬۰۰۰"})
                completed(win.expense_form, {0: "قبض برق", 1: "۱۲۳٬۴۵۶"})
                current = db.summary(win.period)
                self.assertEqual(current["billed"], 623456)
                self.assertEqual(current["debt"], 423456)
                self.assertEqual(current["cash"], 200000)
                self.assertEqual(db.expenses(win.period)[0]["title"], "قبض برق")
            finally:
                win.close()
