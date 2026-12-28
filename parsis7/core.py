"""Pure accounting, Jalali validation and local SQLite storage."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager, closing
from datetime import date, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4
import os
import re
import sqlite3

import jdatetime

APP_ID = 0x50375337
SCHEMA_VERSION = 1
MAX_TOMAN = 999_999_999_999
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
FA_DIGITS = str.maketrans("0123456789,", "۰۱۲۳۴۵۶۷۸۹٬")
MONTH_NAMES = (
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
)
CAT = {
    "utilities": "قبوض آب، برق و گاز",
    "maintenance": "تعمیرات و نگهداری",
    "services": "نظافت و خدمات",
    "other": "سایر هزینه‌ها",
}
METHODS = {
    "equal": "مساوی",
    "people": "بر اساس نفرات",
    "area": "بر اساس متراژ",
    "manual": "سهم دستی",
}
OCCUPANCY = {"owner": "مالک", "tenant": "مستأجر", "vacant": "خالی"}
PAYMENT_METHODS = {
    "transfer": "واریز بانکی",
    "cash": "نقدی",
    "card": "کارت‌به‌کارت",
    "other": "سایر",
}
DEFAULTS = {
    "building": "Parsis7",
    "manager": "",
    "phone": "",
    "address": "",
    "charge": "500000",
    "allocation": "equal",
    "opening_cash": "0",
}


class ValidationError(ValueError):
    """Data rejected safely before it can enter the ledger."""


def format_amount(n: int) -> str:
    return f"{n:,}".translate(FA_DIGITS)


def as_fa(text: str | int) -> str:
    return str(text).translate(FA_DIGITS)


def parse_amount(value: str, *, zero: bool = False) -> int:
    raw = value.strip().translate(DIGITS).replace("٬", ",")
    if re.fullmatch(r"[0-9]{1,12}|[0-9]{1,3}(?:,[0-9]{3}){1,3}", raw) is None:
        raise ValidationError("مبلغ را به صورت عدد صحیح به تومان وارد کنید.")
    return require_amount(int(raw.replace(",", "")), zero=zero)


def require_amount(n: int, *, zero: bool = False) -> int:
    if type(n) is not int or not (0 if zero else 1) <= n <= MAX_TOMAN:
        raise ValidationError("مبلغ خارج از محدوده است.")
    return n


def parse_jalali(value: str) -> str:
    raw = value.strip().translate(DIGITS).replace("-", "/")
    match = re.fullmatch(r"([0-9]{4})/([0-9]{1,2})/([0-9]{1,2})", raw)
    if not match:
        raise ValidationError("تاریخ شمسی را به صورت سال/ماه/روز وارد کنید.")
    try:
        y, m, d = map(int, match.groups())
        if not 1300 <= y <= 1499:
            raise ValueError
        return jdatetime.date(y, m, d).togregorian().isoformat()
    except (ValueError, OverflowError) as exc:
        raise ValidationError("تاریخ شمسی معتبر نیست.") from exc


def jalali(value: str) -> str:
    if not value:
        return "—"
    d = jdatetime.date.fromgregorian(date=date.fromisoformat(value))
    return as_fa(f"{d.year:04}/{d.month:02}/{d.day:02}")


def gregorian(value: str) -> str:
    try:
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
            raise ValueError
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError) as exc:
        raise ValidationError("تاریخ معتبر نیست.") from exc


def period_bounds(period: str) -> tuple[str, str]:
    pr = period.strip().translate(DIGITS).replace("/", "-")
    match = re.fullmatch(r"(13[0-9]{2}|14[0-9]{2})-(0[1-9]|1[0-2])", pr)
    if match is None:
        raise ValidationError("دوره را به صورت سال/ماه شمسی وارد کنید.")
    y, m = map(int, match.groups())
    next_y, next_m = (y + 1, 1) if m == 12 else (y, m + 1)
    return (
        jdatetime.date(y, m, 1).togregorian().isoformat(),
        jdatetime.date(next_y, next_m, 1).togregorian().isoformat(),
    )


def normalize_period(period: str) -> str:
    period_bounds(period)
    return period.strip().translate(DIGITS).replace("/", "-")


def current_period() -> str:
    d = jdatetime.date.today()
    return f"{d.year:04}-{d.month:02}"


def period_title(period: str) -> str:
    y, m = map(int, normalize_period(period).split("-"))
    return f"{MONTH_NAMES[m - 1]} {as_fa(y)}"


def recent_periods(period: str, count: int = 5) -> list[str]:
    y, m = map(int, normalize_period(period).split("-"))
    absolute = y * 12 + m - 1
    return [
        f"{n // 12:04}-{n % 12 + 1:02}"
        for n in range(max(1300 * 12, absolute - count + 1), absolute + 1)
    ]


def allocate(total: int, weights: Mapping[int, int]) -> dict[int, int]:
    """Allocate exact integer shares using deterministic largest remainders."""
    require_amount(total, zero=True)
    if not weights or any(type(w) is not int or w < 0 for w in weights.values()):
        raise ValidationError("وزن سهم واحدها معتبر نیست.")
    denominator = sum(weights.values())
    if denominator == 0:
        raise ValidationError(
            "مجموع وزن واحدها صفر است؛ روش تقسیم یا اطلاعات واحدها را اصلاح کنید."
        )
    parts = {key: divmod(total * weights[key], denominator) for key in sorted(weights)}
    shares = {key: value[0] for key, value in parts.items()}
    left = total - sum(shares.values())
    for key in sorted(parts, key=lambda k: (-parts[k][1], k))[:left]:
        shares[key] += 1
    return shares


SCHEMA = """
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS units(
 id INTEGER PRIMARY KEY, number TEXT UNIQUE NOT NULL, floor TEXT NOT NULL DEFAULT '',
 area INTEGER NOT NULL CHECK(area>=0), people INTEGER NOT NULL CHECK(people>=0),
 occupancy TEXT NOT NULL CHECK(occupancy IN ('owner','tenant','vacant')),
 owner TEXT NOT NULL DEFAULT '', tenant TEXT NOT NULL DEFAULT '',
 phone TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL CHECK(active IN (0,1)),
 note TEXT NOT NULL DEFAULT '', base_override INTEGER CHECK(base_override>=0)
) STRICT;
CREATE TABLE IF NOT EXISTS charges(
 unit_id INTEGER NOT NULL REFERENCES units(id), period TEXT NOT NULL,
 amount INTEGER NOT NULL CHECK(amount>=0), issued_at TEXT NOT NULL,
 PRIMARY KEY(unit_id,period)
) STRICT;
CREATE TABLE IF NOT EXISTS receipts(
 id INTEGER PRIMARY KEY, unit_id INTEGER NOT NULL REFERENCES units(id),
 period TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0), received_on TEXT NOT NULL,
 method TEXT NOT NULL, reference TEXT NOT NULL, note TEXT NOT NULL
) STRICT;
CREATE INDEX IF NOT EXISTS receipts_period ON receipts(period,unit_id);
CREATE INDEX IF NOT EXISTS receipts_date ON receipts(received_on);
CREATE TABLE IF NOT EXISTS expenses(
 id INTEGER PRIMARY KEY, period TEXT NOT NULL, category TEXT NOT NULL,
 title TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0), incurred_on TEXT NOT NULL,
 allocation TEXT NOT NULL, paid_on TEXT, payment_method TEXT NOT NULL,
 reference TEXT NOT NULL, attachment TEXT NOT NULL, note TEXT NOT NULL
) STRICT;
CREATE INDEX IF NOT EXISTS expenses_period ON expenses(period);
CREATE INDEX IF NOT EXISTS expenses_paid ON expenses(paid_on);
CREATE TABLE IF NOT EXISTS shares(
 expense_id INTEGER NOT NULL REFERENCES expenses(id), unit_id INTEGER NOT NULL REFERENCES units(id),
 amount INTEGER NOT NULL CHECK(amount>=0), PRIMARY KEY(expense_id,unit_id)
) STRICT;
"""


def data_path() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    return (
        (Path(base) if base else Path.home() / ".local" / "share")
        / "Parsis7"
        / "parsis7.sqlite3"
    )


class Store:
    """Open short-lived SQLite connections with locked, atomic write operations."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path).resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists() and self.path.stat().st_size:
            self.validate_backup(self.path)
        with self.connection() as con:
            con.executescript(f"""BEGIN IMMEDIATE;
            {SCHEMA}
            PRAGMA application_id={APP_ID};
            PRAGMA user_version={SCHEMA_VERSION};
            COMMIT;""")

    @contextmanager
    def connection(self, *, write: bool = False) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.path, timeout=10)) as con:
            con.row_factory = sqlite3.Row
            con.execute("PRAGMA foreign_keys=ON")
            if write:
                con.execute("BEGIN IMMEDIATE")
            with con:
                yield con

    def settings(self) -> dict[str, str]:
        with self.connection() as con:
            return {**DEFAULTS, **dict(con.execute("SELECT key,value FROM settings"))}

    def save_settings(self, values: Mapping[str, str]) -> None:
        clean = {k: str(v).strip() for k, v in values.items() if k in DEFAULTS}
        if "building" in clean and not clean["building"]:
            raise ValidationError("نام ساختمان خالی است.")
        for k in ("charge", "opening_cash"):
            if k in clean:
                clean[k] = str(parse_amount(clean[k], zero=True))
        if "allocation" in clean and clean["allocation"] not in METHODS:
            raise ValidationError("روش تقسیم نامعتبر است.")
        with self.connection(write=True) as con:
            con.executemany(
                "INSERT INTO settings VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                clean.items(),
            )

    def save_unit(
        self,
        *,
        number: str,
        unit_id: int | None = None,
        floor: str = "",
        area: int = 0,
        people: int = 0,
        occupancy: str = "owner",
        owner: str = "",
        tenant: str = "",
        phone: str = "",
        active: bool = True,
        note: str = "",
        base_override: int | None = None,
    ) -> int:
        n = number.strip().translate(DIGITS)
        if (
            not n
            or len(n) > 20
            or not 0 <= people <= 1000
            or not 0 <= area <= 100_000_000
        ):
            raise ValidationError("شماره واحد، متراژ یا تعداد نفرات معتبر نیست.")
        if occupancy not in OCCUPANCY:
            raise ValidationError("وضعیت سکونت معتبر نیست.")
        if base_override is not None:
            require_amount(base_override, zero=True)
        values = (
            n,
            floor.strip(),
            area,
            0 if occupancy == "vacant" else people,
            occupancy,
            owner.strip(),
            tenant.strip(),
            phone.strip(),
            int(active),
            note.strip(),
            base_override,
        )
        try:
            with self.connection(write=True) as con:
                if unit_id is None:
                    cur = con.execute(
                        "INSERT INTO units(number,floor,area,people,occupancy,owner,tenant,phone,active,note,base_override) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        values,
                    )
                    return int(cur.lastrowid or 0)
                cur = con.execute(
                    "UPDATE units SET number=?,floor=?,area=?,people=?,occupancy=?,owner=?,tenant=?,phone=?,active=?,note=?,base_override=? WHERE id=?",
                    (*values, unit_id),
                )
                if cur.rowcount != 1:
                    raise ValidationError("واحد پیدا نشد.")
                return unit_id
        except sqlite3.IntegrityError as exc:
            raise ValidationError(
                "شماره واحد تکراری است یا مشخصات معتبر نیست."
            ) from exc

    def units(self, *, active: bool = False) -> list[sqlite3.Row]:
        with self.connection() as con:
            return list(
                con.execute(
                    "SELECT * FROM units WHERE (?=0 OR active=1) ORDER BY length(number),number,id",
                    (int(active),),
                )
            )

    def periods(self) -> list[str]:
        with self.connection() as con:
            rows = con.execute(
                "SELECT period FROM charges UNION SELECT period FROM receipts UNION SELECT period FROM expenses"
            )
            return sorted({current_period(), *(r[0] for r in rows)}, reverse=True)

    def issue(self, period: str, amount: int) -> int:
        period = normalize_period(period)
        require_amount(amount, zero=True)
        with self.connection(write=True) as con:
            if not con.execute("SELECT 1 FROM units WHERE active=1").fetchone():
                raise ValidationError("ابتدا حداقل یک واحد فعال تعریف کنید.")
            cur = con.execute(
                """INSERT OR IGNORE INTO charges(unit_id,period,amount,issued_at)
                         SELECT id,?,COALESCE(base_override,?),? FROM units WHERE active=1""",
                (period, amount, date.today().isoformat()),
            )
            return cur.rowcount

    @staticmethod
    def check_unit(con: sqlite3.Connection, unit_id: int) -> None:
        if not con.execute("SELECT 1 FROM units WHERE id=?", (unit_id,)).fetchone():
            raise ValidationError("واحد پیدا نشد.")

    def receipt(
        self,
        unit_id: int,
        period: str,
        amount: int,
        received_on: str,
        *,
        method: str = "transfer",
        reference: str = "",
        note: str = "",
    ) -> int:
        require_amount(amount)
        period = normalize_period(period)
        received_on = gregorian(received_on)
        if method not in PAYMENT_METHODS:
            raise ValidationError("روش دریافت معتبر نیست.")
        with self.connection(write=True) as con:
            self.check_unit(con, unit_id)
            cur = con.execute(
                """INSERT INTO receipts(unit_id,period,amount,received_on,method,reference,note)
                                  VALUES (?,?,?,?,?,?,?)""",
                (
                    unit_id,
                    period,
                    amount,
                    received_on,
                    method,
                    reference.strip(),
                    note.strip(),
                ),
            )
            return int(cur.lastrowid or 0)

    def expense(
        self,
        period: str,
        category: str,
        title: str,
        amount: int,
        incurred_on: str,
        *,
        method: str = "equal",
        paid_on: str | None = None,
        payment_method: str = "transfer",
        reference: str = "",
        attachment: str = "",
        note: str = "",
        manual: Mapping[int, int] | None = None,
        unit_ids: set[int] | None = None,
    ) -> int:
        period = normalize_period(period)
        require_amount(amount)
        incurred_on = gregorian(incurred_on)
        if paid_on is not None:
            paid_on = gregorian(paid_on)
        if (
            category not in CAT
            or method not in METHODS
            or not title.strip()
            or payment_method not in PAYMENT_METHODS
        ):
            raise ValidationError("عنوان، دسته و روش تقسیم یا پرداخت را بررسی کنید.")
        with self.connection(write=True) as con:
            eligible = {
                r["id"]: r for r in con.execute("SELECT * FROM units WHERE active=1")
            }
            if unit_ids is not None:
                if not unit_ids or not unit_ids <= eligible.keys():
                    raise ValidationError("واحدهای انتخابی معتبر نیستند.")
                eligible = {k: eligible[k] for k in unit_ids}
            if not eligible:
                raise ValidationError("ابتدا واحدهای فعال را تعریف کنید.")
            if method == "manual":
                if not manual or not manual.keys() <= eligible.keys():
                    raise ValidationError("سهم‌های دستی معتبر نیستند.")
                shares = {
                    k: require_amount(manual.get(k, 0), zero=True) for k in eligible
                }
                if sum(shares.values()) != amount:
                    raise ValidationError("جمع سهم‌ها باید دقیقاً برابر مبلغ هزینه باشد.")
            else:
                shares = allocate(
                    amount,
                    {
                        k: 1 if method == "equal" else r[method]
                        for k, r in eligible.items()
                    },
                )
            from .attachments import manage_attachment

            attachment = manage_attachment(self, attachment)
            cur = con.execute(
                """INSERT INTO expenses(period,category,title,amount,incurred_on,allocation,paid_on,
                                payment_method,reference,attachment,note) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    period,
                    category,
                    title.strip(),
                    amount,
                    incurred_on,
                    method,
                    paid_on,
                    payment_method,
                    reference.strip(),
                    attachment.strip(),
                    note.strip(),
                ),
            )
            expense_id = int(cur.lastrowid or 0)
            con.executemany(
                "INSERT INTO shares VALUES (?,?,?)",
                ((expense_id, k, v) for k, v in shares.items()),
            )
            return expense_id

    def pay_expense(
        self,
        expense_id: int,
        paid_on: str,
        *,
        method: str = "transfer",
        reference: str = "",
    ) -> None:
        paid_on = gregorian(paid_on)
        if method not in PAYMENT_METHODS:
            raise ValidationError("روش پرداخت معتبر نیست.")
        with self.connection(write=True) as con:
            cur = con.execute(
                "UPDATE expenses SET paid_on=?,payment_method=?,reference=CASE WHEN ?='' THEN reference ELSE ? END WHERE id=? AND paid_on IS NULL",
                (paid_on, method, reference.strip(), reference.strip(), expense_id),
            )
            if cur.rowcount != 1:
                raise ValidationError("هزینه پیدا نشد یا قبلاً پرداخت شده است.")

    def expenses(self, period: str, category: str | None = None) -> list[sqlite3.Row]:
        with self.connection() as con:
            return list(
                con.execute(
                    "SELECT * FROM expenses WHERE period=? AND (? IS NULL OR category=?) ORDER BY incurred_on DESC,id DESC",
                    (normalize_period(period), category, category),
                )
            )

    def expense_shares(self, expense_id: int) -> list[sqlite3.Row]:
        with self.connection() as con:
            return list(
                con.execute(
                    "SELECT u.number,s.amount FROM shares s JOIN units u ON u.id=s.unit_id WHERE s.expense_id=? ORDER BY length(u.number),u.number",
                    (expense_id,),
                )
            )

    def receipts(self, period: str, unit_id: int | None = None) -> list[sqlite3.Row]:
        with self.connection() as con:
            return list(
                con.execute(
                    """SELECT r.*,u.number FROM receipts r JOIN units u ON u.id=r.unit_id
                WHERE r.period=? AND (? IS NULL OR r.unit_id=?) ORDER BY received_on DESC,r.id DESC""",
                    (normalize_period(period), unit_id, unit_id),
                )
            )

    def ledger(
        self, period: str, unit_id: int | None = None
    ) -> list[dict[str, int | str]]:
        period = normalize_period(period)
        with self.connection() as con:
            rows = list(
                con.execute(
                    """WITH movements AS (
                SELECT unit_id,period,amount AS billed,0 AS received FROM charges
                UNION ALL SELECT s.unit_id,e.period,s.amount,0 FROM shares s JOIN expenses e ON e.id=s.expense_id
                UNION ALL SELECT unit_id,period,0,amount FROM receipts),
                opening AS (SELECT unit_id,SUM(billed-received) AS net FROM movements WHERE period<? GROUP BY unit_id),
                s AS (SELECT unit_id,SUM(s.amount) AS share FROM shares s JOIN expenses e ON e.id=s.expense_id
                      WHERE e.period=? GROUP BY unit_id),
                r AS (SELECT unit_id,SUM(amount) AS received FROM receipts WHERE period=? GROUP BY unit_id)
                SELECT u.id,u.number,COALESCE(c.amount,0) AS base,COALESCE(s.share,0) AS share,
                COALESCE(r.received,0) AS received,COALESCE(o.net,0) AS opening
                FROM units u LEFT JOIN charges c ON u.id=c.unit_id AND c.period=?
                LEFT JOIN s ON u.id=s.unit_id LEFT JOIN r ON u.id=r.unit_id LEFT JOIN opening o ON u.id=o.unit_id
                WHERE (? IS NULL OR u.id=?) AND (u.active=1 OR c.unit_id IS NOT NULL OR s.unit_id IS NOT NULL OR
                r.unit_id IS NOT NULL OR o.net<>0) ORDER BY length(u.number),u.number,u.id""",
                    (period, period, period, period, unit_id, unit_id),
                )
            )
        result = []
        for row in rows:
            billed = row["base"] + row["share"]
            collectible = max(row["opening"] + billed, 0)
            net = row["opening"] + billed - row["received"]
            result.append(
                {
                    **dict(row),
                    "billed": billed,
                    "collectible": collectible,
                    "debt": max(net, 0),
                    "credit": max(-net, 0),
                }
            )
        return result

    def summary(self, period: str) -> dict[str, int]:
        start, end = period_bounds(period)
        ledger = self.ledger(period)
        with self.connection() as con:

            def total(query: str, params: tuple[str, ...]) -> int:
                return int(con.execute(query, params).fetchone()[0] or 0)

            received = total(
                "SELECT SUM(amount) FROM receipts WHERE received_on>=? AND received_on<?",
                (start, end),
            )
            paid = total(
                "SELECT SUM(amount) FROM expenses WHERE paid_on>=? AND paid_on<?",
                (start, end),
            )
            total_received = total(
                "SELECT SUM(amount) FROM receipts WHERE received_on<?", (end,)
            )
            total_paid = total(
                "SELECT SUM(amount) FROM expenses WHERE paid_on<?", (end,)
            )
            listed = total(
                "SELECT SUM(amount) FROM expenses WHERE period=?",
                (normalize_period(period),),
            )
        s = {
            key: sum(int(r[key]) for r in ledger)
            for key in ("billed", "debt", "credit", "received", "collectible")
        }
        s.update(
            {
                "opening_debt": sum(max(int(r["opening"]), 0) for r in ledger),
                "opening_credit": sum(max(-int(r["opening"]), 0) for r in ledger),
                "receipts": received,
                "paid": paid,
                "expenses": listed,
                "cash": int(self.settings()["opening_cash"])
                + total_received
                - total_paid,
                "billed_units": sum(int(r["collectible"]) > 0 for r in ledger),
                "settled_units": sum(
                    int(r["collectible"]) > 0 and int(r["debt"]) == 0 for r in ledger
                ),
                "debtor_units": sum(int(r["debt"]) > 0 for r in ledger),
            }
        )
        return s

    @staticmethod
    def validate_backup(path: Path) -> None:
        if not path.is_file():
            raise ValidationError("فایل پایگاه داده پیدا نشد.")
        needed = {"settings", "units", "charges", "receipts", "expenses", "shares"}
        try:
            with closing(
                sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
            ) as con:
                con.execute("PRAGMA trusted_schema=OFF")
                tables = {
                    r[0]
                    for r in con.execute(
                        "SELECT name FROM sqlite_schema WHERE type='table'"
                    )
                }
                if (
                    con.execute("PRAGMA application_id").fetchone()[0] != APP_ID
                    or con.execute("PRAGMA user_version").fetchone()[0]
                    != SCHEMA_VERSION
                    or not needed <= tables
                    or con.execute("PRAGMA quick_check").fetchone()[0] != "ok"
                    or con.execute("PRAGMA foreign_key_check").fetchone() is not None
                ):
                    raise ValidationError(
                        "این فایل پشتیبان سالم و سازگار Parsis7 نیست."
                    )
        except sqlite3.DatabaseError as exc:
            raise ValidationError("فایل پایگاه داده نامعتبر یا آسیب‌دیده است.") from exc

    def backup(self, path: Path) -> Path:
        dest = Path(path).resolve()
        if dest == self.path or dest.exists():
            raise ValidationError("یک نام تازه برای فایل پشتیبان انتخاب کنید.")
        dest.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(
            dir=dest.parent, suffix=".sqlite3", delete=False
        ) as tmp:
            staging = Path(tmp.name)
        try:
            with (
                self.connection() as source,
                closing(sqlite3.connect(staging)) as target,
            ):
                source.backup(target)
            self.validate_backup(staging)
            if dest.exists():
                raise ValidationError("فایل پشتیبان از قبل وجود دارد.")
            staging.replace(dest)
            return dest
        finally:
            staging.unlink(missing_ok=True)

    def restore(self, path: Path) -> Path:
        source_path = Path(path).resolve()
        if source_path == self.path:
            raise ValidationError("نسخه پشتیبان باید فایل جداگانه‌ای باشد.")
        self.validate_backup(source_path)
        name = (
            f"before-restore-{datetime.now():%Y%m%d-%H%M%S}-{uuid4().hex[:6]}.sqlite3"
        )
        recovery = self.backup(self.path.parent / "backups" / name)
        with (
            closing(
                sqlite3.connect(source_path.as_uri() + "?mode=ro", uri=True)
            ) as source,
            self.connection() as target,
        ):
            source.backup(target)
        self.validate_backup(self.path)
        return recovery
