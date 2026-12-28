"""Windows entry point for Parsis7 Building Expense Manager."""

from __future__ import annotations
import argparse
import logging
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PySide6.QtCore import QTimer
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMessageBox

from parsis7.core import Store, data_path
from parsis7.ui import Window


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        type=Path,
        help="Open this separate SQLite file instead of the default user data.",
    )
    parser.add_argument("--demo", action="store_true", help="Open a disposable fictional ledger.")
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Exercise all windows with a temporary ledger, then exit.",
    )
    parser.add_argument(
        "--capture", type=Path, help="Save the smoke-test dashboard screenshot."
    )
    args = parser.parse_args()
    if args.demo and args.database:
        parser.error("--demo cannot be combined with --database")
    if args.capture and not args.smoke_test:
        parser.error("--capture requires --smoke-test")
    logging.basicConfig(level=logging.WARNING)
    app = QApplication(sys.argv[:1])
    app.setApplicationName("Parsis7")
    app.setStyle("Fusion")
    app.setFont(QFont("Tahoma", 9))
    if args.demo:
        from parsis7.demo import seed_demo, LATEST_DEMO_PERIOD

        with TemporaryDirectory(prefix="parsis7-demo-") as tmp:
            db = seed_demo(Path(tmp) / "parsis7-demo.sqlite3")
            win = Window(db, demo=True)
            win.period = LATEST_DEMO_PERIOD
            win.refresh()
            win.show()
            if args.smoke_test:
                def check_demo() -> None:
                    try:
                        for key in win.nav_buttons:
                            win.go(key)
                            app.processEvents()
                        win.go("dashboard")
                        app.processEvents()
                        assert len(db.units()) == 8
                        assert db.summary(win.period)["debt"] > 0
                        if args.capture:
                            assert win.grab().save(str(args.capture), "PNG")
                        app.exit(0)
                    except Exception:
                        logging.exception("Demo smoke test failed")
                        app.exit(1)
                QTimer.singleShot(180, check_demo)
            return app.exec()
    if args.smoke_test:
        with TemporaryDirectory(prefix="parsis7-smoke-") as tmp:
            db = Store(Path(tmp) / "smoke.sqlite3")
            win = Window(db)
            win.show()

            def exercise() -> None:
                try:
                    assert db.units() == []
                    month = win.period
                    a = db.save_unit(number="1", people=2, area=9200)
                    db.save_unit(number="2", people=3, area=10600)
                    db.issue(month, 500000)
                    from datetime import date

                    today = date.today().isoformat()
                    db.expense(
                        month,
                        "utilities",
                        "قبض آب",
                        240000,
                        today,
                        method="people",
                        paid_on=today,
                    )
                    db.receipt(a, month, 250000, today)
                    for key in (
                        "units",
                        "income",
                        "expenses",
                        "reports",
                        "settings",
                        "dashboard",
                    ):
                        win.nav_buttons[key].click()
                        app.processEvents()
                        assert win.page == key
                    assert db.summary(month)["debt"] == 990000
                    shot = win.grab()
                    assert not shot.isNull()
                    if args.capture:
                        assert shot.save(str(args.capture), "PNG")
                    if sys.stdout is not None:
                        print(
                            f"Parsis7 smoke test passed ({app.platformName()}): six sections, allocation, partial receipt, visible render.",
                            flush=True,
                        )
                    app.exit(0)
                except Exception:
                    logging.exception("Smoke test failed")
                    app.exit(1)

            QTimer.singleShot(180, exercise)
            return app.exec()
    try:
        win = Window(Store(args.database or data_path()))
        win.show()
    except Exception:
        logging.exception("Could not open Parsis7")
        QMessageBox.critical(
            None,
            "Parsis7",
            "باز کردن برنامه یا پایگاه داده ممکن نشد. اطلاعات موجود بازنویسی نشد.",
        )
        return 1
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
