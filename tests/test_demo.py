"""Verify that the demo fixture is isolated and financially coherent."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from parsis7.demo import DEMO_PERIODS, seed_demo


class DemoTests(unittest.TestCase):
    def test_fictional_fixture(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "parsis7-demo.sqlite3"
            db = seed_demo(path)
            self.assertEqual(len(db.units()), 8)
            self.assertTrue(all(not r["phone"] for r in db.units()))
            for period in DEMO_PERIODS:
                expenses = db.expenses(period)
                self.assertEqual(len(expenses), 4)
                for expense in expenses:
                    self.assertEqual(sum(r["amount"] for r in db.expense_shares(expense["id"])),
                                     expense["amount"])
                for row in db.ledger(period):
                    self.assertEqual(row["opening"] + row["billed"] - row["received"],
                                     row["debt"] - row["credit"])
            self.assertGreater(db.summary(DEMO_PERIODS[0])["credit"], 0)
            self.assertGreater(db.summary(DEMO_PERIODS[1])["opening_credit"], 0)
            self.assertGreater(db.summary(DEMO_PERIODS[-1])["debt"], 0)
            before = path.read_bytes()
            with self.assertRaises(FileExistsError):
                seed_demo(path)
            self.assertEqual(path.read_bytes(), before)
            with self.assertRaises(ValueError):
                seed_demo(Path(temp) / "parsis7.sqlite3")
            self.assertFalse((Path(temp) / "parsis7.sqlite3").exists())
