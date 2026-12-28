from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile
from parsis7.core import Store, ValidationError
from parsis7.attachments import full_backup, full_restore, attachment_path


class CompletionTests(unittest.TestCase):
    def test_carry_forward(self):
        with TemporaryDirectory() as folder:
            db = Store(Path(folder) / "data.sqlite3")
            a = db.save_unit(number="1")
            b = db.save_unit(number="2")
            db.issue("1403-01", 100)
            db.receipt(a, "1403-01", 150, "2024-04-22")
            db.receipt(b, "1403-01", 40, "2024-03-21")
            db.issue("1403-02", 100)
            rows = db.ledger("1403-02")
            self.assertEqual(
                [(r["opening"], r["debt"], r["credit"]) for r in rows],
                [(-50, 50, 0), (60, 160, 0)],
            )
            db.receipt(b, "1403-02", 30, "2024-04-23")
            self.assertEqual(db.ledger("1403-03")[1]["opening"], 130)
            self.assertEqual(db.summary("1403-01")["receipts"], 40)
            self.assertEqual(db.summary("1403-02")["receipts"], 180)
            self.assertEqual(db.summary("1403-02")["debt"], 180)

    def test_attachment_backup_restore_and_invalid_archive(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            db = Store(root / "a" / "data.sqlite3")
            db.save_unit(number="1")
            source = root / "receipt.pdf"
            source.write_bytes(b"sample receipt")
            db.expense(
                "1403-01",
                "utilities",
                "water",
                100,
                "2024-03-20",
                attachment=str(source),
            )
            source.unlink()
            ref = db.expenses("1403-01")[0]["attachment"]
            self.assertEqual(attachment_path(db, ref).read_bytes(), b"sample receipt")
            package = root / "backup.zip"
            full_backup(db, package)
            target = Store(root / "b" / "data.sqlite3")
            target.save_unit(number="2")
            full_restore(target, package)
            self.assertEqual(target.units()[0]["number"], "1")
            self.assertEqual(
                attachment_path(
                    target, target.expenses("1403-01")[0]["attachment"]
                ).read_bytes(),
                b"sample receipt",
            )
            bad = root / "bad.zip"
            with ZipFile(bad, "w") as z:
                z.writestr("../outside", "bad")
            with self.assertRaises(ValidationError):
                full_restore(target, bad)
            self.assertEqual(target.units()[0]["number"], "1")
            damaged = root / "damaged.zip"
            damaged.write_bytes(b"broken")
            with self.assertRaises(ValidationError):
                full_restore(target, damaged)
            self.assertEqual(target.units()[0]["number"], "1")

    def test_tampered_backup_does_not_replace_current_data(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            db = Store(root / "original" / "data.sqlite3")
            db.save_unit(number="1")
            original = root / "receipt.txt"
            original.write_bytes(b"receipt")
            db.expense(
                "1403-01",
                "other",
                "document",
                7,
                "2024-03-20",
                attachment=str(original),
            )
            package = root / "good.zip"
            full_backup(db, package)
            target = Store(root / "target" / "data.sqlite3")
            target.save_unit(number="2")
            bad = root / "tampered.zip"
            with ZipFile(package) as source, ZipFile(bad, "w") as dest:
                for name in source.namelist():
                    dest.writestr(
                        name,
                        b"tampered"
                        if name.startswith("attachments/")
                        else source.read(name),
                    )
            with self.assertRaises(ValidationError):
                full_restore(target, bad)
            self.assertEqual(target.units()[0]["number"], "2")
            ref = db.expenses("1403-01")[0]["attachment"]
            collision = attachment_path(target, ref)
            collision.parent.mkdir(parents=True, exist_ok=True)
            collision.write_bytes(b"existing bytes")
            with self.assertRaises(ValidationError):
                full_restore(target, package)
            self.assertEqual(target.units()[0]["number"], "2")
            self.assertEqual(collision.read_bytes(), b"existing bytes")

    def test_legacy_attachment_is_portable_in_archive(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            db = Store(root / "old" / "data.sqlite3")
            db.save_unit(number="1")
            original = root / "legacy.txt"
            original.write_bytes(b"legacy receipt")
            e = db.expense("1403-01", "other", "legacy", 10, "2024-03-20")
            missing = db.expense("1403-01", "other", "missing", 20, "2024-03-20")
            with db.connection(write=True) as con:
                con.execute(
                    "UPDATE expenses SET attachment=? WHERE id=?", (str(original), e)
                )
                con.execute(
                    "UPDATE expenses SET attachment=? WHERE id=?",
                    (str(root / "missing.txt"), missing),
                )
            package = root / "portable.zip"
            self.assertEqual(full_backup(db, package), 1)
            original.unlink()
            restored = Store(root / "new" / "data.sqlite3")
            _, warning = full_restore(restored, package)
            self.assertEqual(warning, 1)
            rows = {r["title"]: r for r in restored.expenses("1403-01")}
            self.assertEqual(
                attachment_path(restored, rows["legacy"]["attachment"]).read_bytes(),
                b"legacy receipt",
            )
