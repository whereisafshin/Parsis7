"""Deterministic fictional demo. Never seed or overwrite an existing database."""
from pathlib import Path
import argparse

from .core import Store, parse_jalali

DEMO_PERIODS = ("1405-08", "1405-09", "1405-10")
LATEST_DEMO_PERIOD = DEMO_PERIODS[-1]


def seed_demo(path: Path) -> Store:
    path = path.resolve()
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite {path.name}")
    if path.name != "parsis7-demo.sqlite3":
        raise ValueError("Demo requires the dedicated parsis7-demo.sqlite3 filename.")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive file creation protects even against concurrent runs.
    with path.open("xb"):
        pass
    db = Store(path)
    db.save_settings({"building": "Parsis7 - نمونه", "manager": "مدیر نمونه",
                      "charge": "500000", "opening_cash": "1000000"})
    units = []
    for i in range(1, 9):
        occupancy = "vacant" if i == 8 else ("tenant" if i % 2 == 0 else "owner")
        units.append(db.save_unit(number=str(i), floor=str((i + 1) // 2),
            area=7200 + i * 600, people=(i % 4) + 1, occupancy=occupancy,
            owner=f"مالک نمونه {i:02}", tenant=f"مستاجر نمونه {i:02}" if occupancy == "tenant" else "",
            note="اطلاعات کاملاً ساختگی"))
    for index, period in enumerate(DEMO_PERIODS):
        def day(n: int) -> str:
            return parse_jalali(f"{period}/{n:02}")
        db.issue(period, 500000)
        # Store the actual illustrative issuance date rather than wall-clock time.
        with db.connection(write=True) as con:
            con.execute("UPDATE charges SET issued_at=? WHERE period=?", (day(1), period))
        for j, (category, title, amount, method) in enumerate((
            ("utilities", "قبض آب و برق نمونه", 680001, "people"),
            ("maintenance", "تعمیر آسانسور نمونه", 425000, "area"),
            ("services", "نظافت نمونه", 320000, "equal"),
            ("other", "خرید ملزومات نمونه", 190000, "equal"),
        )):
            db.expense(period, category, title, amount + index * 25000,
                       day(2+j), method=method, paid_on=None if j == 3 else day(6+j),
                       reference=f"DEMO-EXP-{index+1}-{j+1}")
        rows = {int(r["id"]): r for r in db.ledger(period)}
        for i, unit in enumerate(units):
            owed = int(rows[unit]["collectible"])
            if i == 3:  # consistently unpaid
                continue
            if i == 1:  # partially paid
                amount = owed // 2
            elif i == 2 and index == 0:  # credit carries forward
                amount = owed + 200000
            elif i == 4 and index == 0:  # later physical receipt, assigned here
                db.receipt(unit, period, owed, parse_jalali(f"{DEMO_PERIODS[1]}/03"),
                           reference="DEMO-LATE", note="پرداخت نمونه با تاخیر")
                continue
            else:
                amount = owed
            if amount:
                db.receipt(unit, period, amount, day(12+i),
                           reference=f"DEMO-PAY-{index+1}-{i+1}")
    return db


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    db = seed_demo(args.path)
    for period in DEMO_PERIODS:
        print(period, db.summary(period))


if __name__ == "__main__":
    main()
