from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

from parsis7.core import (
    Store,
    allocate,
    parse_amount,
    parse_jalali,
    period_bounds,
    ValidationError,
)


class MoneyTests(unittest.TestCase):
    def test_integer_toman_input_and_rejection(self):
        self.assertEqual(parse_amount("۱۲٬۳۴۵"), 12345)
        for bad in ["", "-1", "1.2", "۱٬۲", "1e3", "0"]:
            with self.subTest(bad=bad), self.assertRaises(ValidationError):
                parse_amount(bad)

    def test_allocation_exact_and_stable(self):
        self.assertEqual(allocate(10, {3: 1, 1: 1, 2: 1}), {1: 4, 2: 3, 3: 3})
        self.assertEqual(allocate(11, {1: 0, 2: 3, 3: 1}), {1: 0, 2: 8, 3: 3})
        with self.assertRaises(ValidationError):
            allocate(10, {1: 0, 2: 0})

    def test_jalali_date_and_month_boundaries(self):
        self.assertEqual(parse_jalali("۱۴۰۳/۰۱/۰۱"), "2024-03-20")
        self.assertEqual(period_bounds("1403-01"), ("2024-03-20", "2024-04-20"))
        with self.assertRaises(ValidationError):
            parse_jalali("۱۴۰۴/۱۲/۳۰")
        with self.assertRaises(ValidationError):
            period_bounds("1403-13")


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.db = Store(self.root / "test.sqlite3")
        self.period = "1403-01"
        self.event = "2024-03-20"

    def units(self):
        return (
            self.db.save_unit(number="۱", people=1, area=8500),
            self.db.save_unit(number="۲", people=3, area=9500),
        )

    def test_empty_start_and_update_without_duplicate_number(self):
        self.assertEqual(self.db.units(), [])
        self.assertEqual(self.db.summary(self.period)["cash"], 0)
        a, b = self.units()
        self.db.save_unit(
            unit_id=a, number="1", owner="Owner", occupancy="vacant", people=0
        )
        self.assertEqual(self.db.units()[0]["owner"], "Owner")
        with self.assertRaises(ValidationError):
            self.db.save_unit(unit_id=b, number="۱")
        self.assertEqual(len(self.db.units()), 2)

    def test_charges_are_idempotent_and_preserve_original_amount(self):
        self.units()
        self.assertEqual(self.db.issue(self.period, 500), 2)
        self.assertEqual(self.db.issue(self.period, 800), 0)
        self.assertEqual([r["base"] for r in self.db.ledger(self.period)], [500, 500])

    def test_receipts_separate_credit_and_debt_without_netting_units(self):
        a, b = self.units()
        self.db.issue(self.period, 500)
        self.db.receipt(a, self.period, 700, self.event)
        self.db.receipt(b, self.period, 100, self.event)
        s = self.db.summary(self.period)
        self.assertEqual(
            (s["debt"], s["credit"], s["receipts"], s["cash"]), (400, 200, 800, 800)
        )
        with self.assertRaises(ValidationError):
            self.db.receipt(a, self.period, 0, self.event)

    def test_expense_share_and_cash_are_not_double_counted(self):
        a, b = self.units()
        self.db.issue(self.period, 500)
        expense = self.db.expense(
            self.period, "utilities", "Water", 101, self.event, method="people"
        )
        s = self.db.summary(self.period)
        self.assertEqual((s["billed"], s["expenses"], s["cash"]), (1101, 101, 0))
        self.assertEqual([r["share"] for r in self.db.ledger(self.period)], [25, 76])
        self.db.pay_expense(expense, "2024-04-21")
        self.assertEqual(self.db.summary(self.period)["cash"], 0)
        self.assertEqual(self.db.summary("1403-02")["cash"], -101)

    def test_invalid_manual_allocation_is_atomic(self):
        a, b = self.units()
        with self.assertRaises(ValidationError):
            self.db.expense(
                self.period,
                "other",
                "Other",
                100,
                self.event,
                method="manual",
                manual={a: 80, b: 19},
            )
        self.assertEqual(self.db.expenses(self.period), [])
        self.db.expense(
            self.period,
            "other",
            "Other",
            80,
            self.event,
            method="manual",
            manual={a: 80},
        )
        self.assertEqual([r["share"] for r in self.db.ledger(self.period)], [80, 0])

    def test_backup_validate_and_safe_restore(self):
        self.units()
        snap = self.root / "snapshot.sqlite3"
        self.db.backup(snap)
        self.db.save_unit(number="3")
        invalid = self.root / "invalid.sqlite3"
        with closing(sqlite3.connect(invalid)) as conn:
            conn.execute("CREATE TABLE unrelated(x)")
        with self.assertRaises(ValidationError):
            self.db.restore(invalid)
        self.assertEqual(len(self.db.units()), 3)
        recovery = self.db.restore(snap)
        self.assertEqual(len(self.db.units()), 2)
        self.assertEqual(len(Store(recovery).units()), 3)

    def test_money_amount_ceiling(self):
        with self.assertRaises(ValidationError):
            parse_amount("999999999999999999999")


if __name__ == "__main__":
    unittest.main()
