"""Validating Qt dialogs used by the Parsis7 application."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
import logging
import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QMessageBox,
    QScrollArea,
    QTableWidgetItem,
    QTextEdit,
    QWidget,
)

from .attachments import full_backup, full_restore
from .core import (
    CAT,
    DIGITS,
    METHODS,
    OCCUPANCY,
    PAYMENT_METHODS,
    ValidationError,
    as_fa,
    format_amount,
    jalali,
    normalize_period,
    parse_amount,
    parse_jalali,
)
from .widgets import MUTED, RTL, button, combo, field, label, line, panel, table, vbox

log = logging.getLogger(__name__)


def notice(parent: QWidget, text: str, *, error: bool = False) -> None:
    cls = QMessageBox
    if error:
        cls.warning(parent, "Parsis7", text)
    else:
        cls.information(parent, "Parsis7", text)


def form(
    parent: QWidget,
    title: str,
    description: str,
    fields: list[tuple[str, QWidget]],
    save: Callable[[], None],
    extra: QWidget | None = None,
) -> bool:
    """Present editable fields and only close after the storage action succeeds."""
    dlg = QDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setLayoutDirection(RTL)
    dlg.resize(740, 450)
    outer = vbox(dlg, (19, 16, 19, 15), 12)
    outer.addWidget(label(title, 22, bold=True))
    detail = label(description, 12, MUTED)
    detail.setWordWrap(True)
    outer.addWidget(detail)
    scroll = QScrollArea(dlg)
    scroll.setWidgetResizable(True)
    scroll.setMinimumHeight(185)
    scroll.setMaximumHeight(520)
    p, pv = panel()
    g = QGridLayout()
    g.setHorizontalSpacing(14)
    g.setVerticalSpacing(11)
    for i, (name, w) in enumerate(fields):
        g.addWidget(field(name, w), i // 2, i % 2)
    pv.addLayout(g)
    if extra is not None:
        pv.addWidget(extra)
    pv.addStretch()
    scroll.setWidget(p)
    outer.addWidget(scroll, 1)
    if extra is not None:
        dlg.resize(770, 660)
    h = QHBoxLayout()
    error_label = label("", 12, "#A93F2F")
    error_label.setWordWrap(True)
    outer.addWidget(error_label)
    outer.addLayout(h)

    def run() -> None:
        try:
            save()
        except ValidationError as exc:
            error_label.setText(str(exc))
        except (sqlite3.Error, OSError):
            log.exception("Local form write failed")
            error_label.setText(
                "ذخیره ممکن نشد. دسترسی فایل یا فضای دیسک را بررسی کنید و دوباره تلاش کنید."
            )
        else:
            dlg.accept()

    h.addWidget(button("ذخیره", run, "", kind="primary"))
    h.addWidget(button("انصراف", dlg.reject))
    h.addStretch()
    return dlg.exec() == QDialog.DialogCode.Accepted


def note_field(value: str = "") -> QTextEdit:
    w = QTextEdit()
    w.setAcceptRichText(False)
    w.setPlainText(value)
    w.setFixedHeight(61)
    return w


def int_text(value: str, *, max_value: int, default: int = 0) -> int:
    value = value.strip().translate(DIGITS)
    if not value:
        return default
    if (
        not value.isascii()
        or not value.isdigit()
        or len(value) > 10
        or int(value) > max_value
    ):
        raise ValidationError("عدد وارد شده معتبر نیست.")
    return int(value)


def area_text(value: str) -> int:
    raw = value.strip().translate(DIGITS).replace("٫", ".")
    try:
        if not raw:
            return 0
        n = Decimal(raw)
        if (
            not n.is_finite()
            or n < 0
            or n > 1_000_000
            or n * 100 != (n * 100).to_integral_value()
        ):
            raise ValueError
        return int(n * 100)
    except (ValueError, InvalidOperation) as exc:
        raise ValidationError("متراژ را با حداکثر دو رقم اعشار وارد کنید.") from exc


class FormActions:
    """Dialog methods. The desktop window supplies db, period and refresh hooks."""

    def unit_form(self, unit: sqlite3.Row | None = None) -> None:
        def val(k: str, default: object = "") -> object:
            return unit[k] if unit is not None else default

        number = line(as_fa(str(val("number"))), max_length=20)
        floor = line(as_fa(str(val("floor"))), max_length=40)
        area = line(as_fa(f"{int(val('area', 0)) / 100:g}"))
        people = line(as_fa(int(val("people", 0))))
        occupancy = combo(
            ((v, k) for k, v in OCCUPANCY.items()), val("occupancy", "owner")
        )
        owner = line(str(val("owner")))
        tenant = line(str(val("tenant")))
        phone = line(str(val("phone")), max_length=50)
        original = val("base_override", None)
        base = line(
            format_amount(int(original)) if original is not None else "",
            "خالی = شارژ پیش‌فرض",
        )
        note = note_field(str(val("note")))
        active = QCheckBox("واحد فعال است")
        active.setChecked(bool(val("active", True)))
        extras, ev = panel()
        ev.addWidget(active)
        ev.addWidget(field("یادداشت", note))

        def save() -> None:
            selected = str(occupancy.currentData())
            self.db.save_unit(
                unit_id=int(unit["id"]) if unit is not None else None,
                number=number.text(),
                floor=floor.text(),
                area=area_text(area.text()),
                people=int_text(people.text(), max_value=1000),
                occupancy=selected,
                owner=owner.text(),
                tenant=tenant.text(),
                phone=phone.text(),
                active=active.isChecked(),
                note=note.toPlainText(),
                base_override=parse_amount(base.text(), zero=True)
                if base.text().strip()
                else None,
            )

        if form(
            self,
            "ویرایش واحد" if unit is not None else "تعریف واحد",
            "اطلاعات سکونت را تغییر دهید؛ سوابق شارژ و دریافت‌های قبلی حفظ می‌شوند.",
            [
                ("شماره واحد", number),
                ("طبقه", floor),
                ("متراژ (متر مربع)", area),
                ("تعداد افراد", people),
                ("نوع سکونت", occupancy),
                ("نام مالک", owner),
                ("نام مستأجر", tenant),
                ("شماره تماس", phone),
                ("شارژ اختصاصی (تومان)", base),
            ],
            save,
            extras,
        ):
            self.refresh("اطلاعات واحد ذخیره شد.")

    def receipt_form(self, unit_id: int | None = None) -> None:
        units = self.db.units()
        if not units:
            notice(
                self, "ابتدا در بخش «واحدها و ساکنان» یک واحد تعریف کنید.", error=True
            )
            return
        unit = combo(((f"واحد {as_fa(r['number'])}", r["id"]) for r in units), unit_id)
        period = line(as_fa(self.period).replace("-", "/"))
        received_on = line(jalali(date.today().isoformat()))
        amount = line(placeholder="تومان")
        method = combo(((v, k) for k, v in PAYMENT_METHODS.items()), "transfer")
        ref = line(max_length=100)
        note = note_field()
        guide = label("", 12, MUTED)
        guide.setWordWrap(True)

        def update_guide() -> None:
            try:
                p = normalize_period(period.text())
            except ValidationError:
                guide.setText("دوره را به صورت سال/ماه شمسی وارد کنید.")
                return
            rows = self.db.ledger(p, int(unit.currentData()))
            debt = int(rows[0]["debt"]) if rows else 0
            credit = int(rows[0]["credit"]) if rows else 0
            guide.setText(
                f"مانده بدهی این دوره: {format_amount(debt)} تومان  |  بستانکاری: {format_amount(credit)} تومان"
            )

        unit.currentIndexChanged.connect(update_guide)
        period.editingFinished.connect(update_guide)
        update_guide()
        extra, ev = panel()
        ev.addWidget(guide)
        ev.addWidget(field("یادداشت", note))

        def save() -> None:
            p = normalize_period(period.text())
            v = parse_amount(amount.text())
            uid = int(unit.currentData())
            rows = self.db.ledger(p, uid)
            debt = int(rows[0]["debt"]) if rows else 0
            if (
                v > debt
                and QMessageBox.question(
                    self,
                    "ثبت بستانکاری",
                    f"{format_amount(v - debt)} تومان از این دریافت، بستانکاری قابل انتقال به دوره بعد خواهد شد. ادامه می‌دهید؟",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                != QMessageBox.StandardButton.Yes
            ):
                raise ValidationError("ثبت دریافت انجام نشد.")
            self.db.receipt(
                uid,
                p,
                v,
                parse_jalali(received_on.text()),
                method=str(method.currentData()),
                reference=ref.text(),
                note=note.toPlainText(),
            )
            self.period = p

        if form(
            self,
            "ثبت دریافت از واحد",
            "واریز ناقص مجاز است؛ اضافه پرداخت به صورت بستانکاری به دوره‌های بعد منتقل می‌شود.",
            [
                ("واحد", unit),
                ("دوره شمسی", period),
                ("مبلغ (تومان)", amount),
                ("تاریخ دریافت (شمسی)", received_on),
                ("روش دریافت", method),
                ("کد پیگیری", ref),
            ],
            save,
            extra,
        ):
            self.page = "income"
            self.refresh("دریافت ثبت شد.")

    def issue_form(self) -> None:
        if not self.db.units(active=True):
            notice(self, "ابتدا یک واحد فعال تعریف کنید.", error=True)
            return
        month = line(as_fa(self.period).replace("-", "/"))
        amount = line(format_amount(int(self.db.settings()["charge"])))
        issued = 0

        def save() -> None:
            nonlocal issued
            p = normalize_period(month.text())
            issued = self.db.issue(p, parse_amount(amount.text(), zero=True))
            self.period = p

        if form(
            self,
            "صدور شارژ ماهانه",
            "شارژ برای واحدهای فعالِ بدون شارژ این دوره صادر می‌شود. ردیف‌های قبلی تغییر نمی‌کنند. مبلغ اختصاصی واحد در اولویت است.",
            [("دوره شمسی", month), ("شارژ پایه (تومان)", amount)],
            save,
        ):
            self.refresh(
                f"شارژ برای {as_fa(issued)} واحد جدید صادر شد."
                if issued
                else "شارژ این دوره قبلاً صادر شده است."
            )

    def expense_form(self) -> None:
        units = self.db.units(active=True)
        if not units:
            notice(self, "ابتدا حداقل یک واحد فعال تعریف کنید.", error=True)
            return
        category = combo(((v, k) for k, v in CAT.items()), self.category or "utilities")
        title = line(placeholder="مثلاً قبض آب یا سرویس آسانسور")
        period = line(as_fa(self.period).replace("-", "/"))
        amount = line(placeholder="تومان")
        incurred = line(jalali(date.today().isoformat()))
        allocation = combo(
            ((v, k) for k, v in METHODS.items()), self.db.settings()["allocation"]
        )
        paid = combo([("پرداخت نشده", False), ("پرداخت شد", True)], False)
        paid_date = line(jalali(date.today().isoformat()))
        paid_date.setEnabled(False)
        paid_method = combo(((v, k) for k, v in PAYMENT_METHODS.items()), "transfer")
        paid_method.setEnabled(False)
        paid.currentIndexChanged.connect(
            lambda: (
                paid_date.setEnabled(bool(paid.currentData())),
                paid_method.setEnabled(bool(paid.currentData())),
            )
        )
        ref = line()
        attachment = line(placeholder="اختیاری؛ کپی رسید در برنامه", max_length=2048)
        attachment.setReadOnly(True)
        att = QWidget()
        ah = QHBoxLayout(att)
        ah.setContentsMargins(0, 0, 0, 0)
        ah.addWidget(attachment, 1)

        def choose_attachment() -> None:
            name, _ = QFileDialog.getOpenFileName(self, "انتخاب رسید")
            if name:
                attachment.setText(name)

        ah.addWidget(button("انتخاب", choose_attachment))
        note = note_field()
        extra, ev = panel(
            "واحدهای مشمول و سهم دستی",
            "واحدهای مشمول را مشخص کنید. در حالت سهم دستی، جمع مبالغ باید دقیقاً برابر هزینه باشد.",
        )
        shares = table(
            ("مشمول", "واحد", "نفرات", "متراژ", "سهم دستی (تومان)"), [], min_height=135
        )
        shares.setRowCount(len(units))
        shares.setMaximumHeight(174)
        entries = []
        for row, u in enumerate(units):
            checked = QCheckBox()
            checked.setChecked(True)
            shares.setCellWidget(row, 0, checked)
            for col, data in enumerate(
                (as_fa(u["number"]), as_fa(u["people"]), as_fa(f"{u['area'] / 100:g}")),
                1,
            ):
                cell = QTableWidgetItem(data)
                cell.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                shares.setItem(row, col, cell)
            value = line("۰")
            value.setEnabled(allocation.currentData() == "manual")
            shares.setCellWidget(row, 4, value)
            entries.append((int(u["id"]), checked, value))
        allocation.currentIndexChanged.connect(
            lambda: [
                f.setEnabled(allocation.currentData() == "manual")
                for _, _, f in entries
            ]
        )
        ev.addWidget(shares)
        ev.addWidget(field("یادداشت", note))

        def save() -> None:
            p = normalize_period(period.text())
            selected = {uid for uid, on, _ in entries if on.isChecked()}
            mode = str(allocation.currentData())
            manual = None
            if mode == "manual":
                manual = {
                    uid: parse_amount(f.text() or "0", zero=True)
                    for uid, on, f in entries
                    if on.isChecked()
                }
            self.db.expense(
                p,
                str(category.currentData()),
                title.text(),
                parse_amount(amount.text()),
                parse_jalali(incurred.text()),
                method=mode,
                paid_on=parse_jalali(paid_date.text()) if paid.currentData() else None,
                payment_method=str(paid_method.currentData()),
                reference=ref.text(),
                attachment=attachment.text(),
                note=note.toPlainText(),
                manual=manual,
                unit_ids=selected,
            )
            self.period = p

        if form(
            self,
            "ثبت هزینه جدید",
            "ثبت هزینه و تخصیص سهم واحدها با یک تراکنش انجام می‌شود؛ فقط هزینه پرداخت‌شده از صندوق کسر می‌شود.",
            [
                ("عنوان هزینه", title),
                ("دسته هزینه", category),
                ("مبلغ (تومان)", amount),
                ("تاریخ هزینه (شمسی)", incurred),
                ("دوره صورتحساب", period),
                ("روش تقسیم", allocation),
                ("وضعیت پرداخت", paid),
                ("تاریخ پرداخت (شمسی)", paid_date),
                ("روش پرداخت", paid_method),
                ("شماره قبض / سند", ref),
                ("پیوست رسید", att),
            ],
            save,
            extra,
        ):
            self.page = "expenses"
            self.refresh("هزینه و سهم واحدها ثبت شد.")

    def settle_expense(self, expense: sqlite3.Row) -> None:
        if expense["paid_on"]:
            notice(self, "این هزینه قبلاً پرداخت شده است.")
            return
        when = line(jalali(date.today().isoformat()))
        method = combo(((v, k) for k, v in PAYMENT_METHODS.items()), "transfer")
        ref = line(expense["reference"])
        if form(
            self,
            "ثبت پرداخت هزینه",
            f"{expense['title']} | {format_amount(expense['amount'])} تومان",
            [
                ("تاریخ پرداخت (شمسی)", when),
                ("روش پرداخت", method),
                ("شماره مرجع", ref),
            ],
            lambda: self.db.pay_expense(
                expense["id"],
                parse_jalali(when.text()),
                method=str(method.currentData()),
                reference=ref.text(),
            ),
        ):
            self.refresh("پرداخت هزینه ثبت شد.")

    def backup_dialog(self) -> None:
        from datetime import datetime

        name, _ = QFileDialog.getSaveFileName(
            self,
            "ذخیره نسخه پشتیبان",
            f"Parsis7-{datetime.now():%Y%m%d-%H%M%S}.zip",
            "Parsis7 backup (*.zip)",
        )
        if not name:
            return
        try:
            missing = full_backup(self.db, Path(name).with_suffix(".zip"))
        except (ValidationError, OSError, sqlite3.Error) as exc:
            notice(
                self,
                str(exc)
                if isinstance(exc, ValidationError)
                else "ایجاد نسخه پشتیبان ممکن نشد.",
                error=True,
            )
        else:
            self.refresh("نسخه پشتیبان ذخیره شد.")
            if missing:
                notice(self, f"{missing} فایل رسید قدیمی در دسترس نبود.", error=True)

    def restore_dialog(self) -> None:
        name, _ = QFileDialog.getOpenFileName(
            self, "انتخاب نسخه پشتیبان", filter="Parsis7 backup (*.zip *.sqlite3 *.db)"
        )
        if not name:
            return
        try:
            if (
                QMessageBox.question(
                    self,
                    "تأیید بازیابی",
                    "اطلاعات فعال با نسخه انتخابی جایگزین می‌شود. ابتدا یک نسخه بازیابی از اطلاعات فعلی نگه داشته می‌شود. ادامه؟",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                != QMessageBox.StandardButton.Yes
            ):
                return
            recovery, missing = full_restore(self.db, Path(name))
        except (ValidationError, OSError, sqlite3.Error) as exc:
            notice(
                self,
                str(exc) if isinstance(exc, ValidationError) else "بازیابی ممکن نشد.",
                error=True,
            )
        else:
            self.refresh(f"نسخه بازیابی ذخیره شد: {recovery.name}")
            if missing:
                notice(self, f"{missing} فایل رسید قدیمی در دسترس نیست.", error=True)
