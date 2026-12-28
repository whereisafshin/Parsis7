"""Production Parsis7 desktop UI. All screen data comes from the local store."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path
import logging
import sqlite3

from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QProgressBar,
    QScrollArea,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from .core import (
    CAT,
    METHODS,
    OCCUPANCY,
    PAYMENT_METHODS,
    Store,
    ValidationError,
    as_fa,
    current_period,
    format_amount,
    jalali,
    normalize_period,
    period_title,
    recent_periods,
)
from .forms import FormActions, form, notice
from .attachments import display_attachment
from .reports import REPORT_TYPES, display, export_report, make_report
from .widgets import (
    AMBER,
    BLUE,
    CENTER,
    MUTED,
    PURPLE,
    RTL,
    STYLE,
    TEAL,
    TEXT,
    Trend,
    badge,
    button,
    combo,
    field,
    icon,
    label,
    line,
    metric,
    panel,
    table,
    vbox,
)

log = logging.getLogger(__name__)
NAV = (
    ("dashboard", "داشبورد", "grid"),
    ("units", "واحدها و ساکنان", "building"),
    ("income", "شارژ و دریافتی‌ها", "wallet"),
    ("expenses", "هزینه‌ها", "receipt"),
    ("reports", "گزارش‌ها", "chart"),
    ("settings", "تنظیمات", "settings"),
)


def status(row: dict[str, int | str]) -> str:
    if int(row["credit"]):
        return "بستانکار"
    if not int(row["billed"]) and not int(row["opening"]):
        return "بدون صورتحساب"
    if not int(row["debt"]):
        return "تسویه"
    return "پرداخت ناقص" if int(row["received"]) else "بدهکار"


def selection(t: QTableWidget, rows: Sequence) -> object | None:
    i = t.currentRow()
    return rows[i] if 0 <= i < len(rows) else None


def empty_hint(v: QVBoxLayout, text: str) -> None:
    p, pv = panel(soft=True)
    l = label(text, 12, MUTED)
    l.setWordWrap(True)
    pv.addWidget(l)
    v.addWidget(p)


class Window(QWidget, FormActions):
    """RTL financial workspace with six sections and a shared period selector."""

    def __init__(self, db: Store, *, demo: bool = False) -> None:
        super().__init__()
        self.db = db
        self.period = current_period()
        self.page = "dashboard"
        self.category = None
        self.report_kind = "monthly"
        self.report_unit = None
        self.unit_query = ""
        self.unit_status = "all"
        self.income_filter = "all"
        self.history_unit = None
        self.setObjectName("root")
        self.setLayoutDirection(RTL)
        self.setStyleSheet(STYLE)
        self.setWindowTitle("Parsis7 | Building Expense Manager" + (" | DEMO" if demo else ""))
        self.resize(1240, 860)
        self.setMinimumSize(800, 560)
        self.root = vbox(self, spacing=0)
        self.top = QFrame()
        self.top.setObjectName("top")
        self.root.addWidget(self.top)
        top = vbox(self.top, (22, 13, 22, 7), 8)
        head = QHBoxLayout()
        head.setSpacing(10)
        logo = label("P7", 21, "#FFFFFF", True, CENTER)
        logo.setFixedSize(43, 43)
        logo.setStyleSheet(
            "background:#117C67;color:white;border-radius:11px;font:bold 21px 'Segoe UI';"
        )
        head.addWidget(logo)
        brand = vbox(spacing=1)
        brand.addWidget(label("Parsis7", 22, TEXT, True))
        brand.addWidget(label("Building Expense Manager", 10, MUTED))
        head.addLayout(brand)
        head.addStretch()
        head.addWidget(badge("●  ذخیره محلی"))
        self.month = combo([], self.period)
        self.month.setMinimumWidth(124)
        self.month.activated.connect(self.select_period)
        head.addWidget(self.month)
        head.addWidget(button("انتخاب دوره", self.change_period, "calendar"))
        head.addWidget(
            button("ثبت دریافت", lambda: self.receipt_form(), "plus", kind="primary")
        )
        top.addLayout(head)
        if demo:
            demo_banner = label("نسخه آزمایشی | اطلاعات ساختگی است؛ تغییرات پس از بستن برنامه پاک می‌شوند.", 11, AMBER, True)
            top.addWidget(demo_banner)
        nav = QHBoxLayout()
        nav.setSpacing(3)
        self.nav_buttons = {}
        for k, n, g in NAV:
            b = button(n, lambda key=k: self.go(key), g, kind="nav")
            b.setMinimumWidth(113 if k in ("units", "income") else 87)
            self.nav_buttons[k] = b
            nav.addWidget(b, 1)
        top.addLayout(nav)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setLayoutDirection(RTL)
        self.root.addWidget(self.scroll, 1)
        self.footer = label("", 11, MUTED)
        self.footer.setContentsMargins(16, 3, 16, 5)
        self.root.addWidget(self.footer)
        self.go("dashboard")

    def select_period(self) -> None:
        p = self.month.currentData()
        if isinstance(p, str):
            self.period = p
            self.refresh()

    def change_period(self) -> None:
        p = line(as_fa(self.period).replace("-", "/"))

        def set_period() -> None:
            self.period = normalize_period(p.text())

        if form(
            self,
            "انتخاب دوره",
            "دوره مالی شمسی را به صورت سال/ماه وارد کنید.",
            [("دوره", p)],
            set_period,
        ):
            self.refresh()

    def go(self, key: str) -> None:
        self.page = key
        self.refresh()

    def refresh(self, message: str = "") -> None:
        self.month.blockSignals(True)
        self.month.clear()
        for p in sorted({self.period, *self.db.periods()}, reverse=True):
            self.month.addItem(period_title(p), p)
        self.month.setCurrentIndex(self.month.findData(self.period))
        self.month.blockSignals(False)
        for key, _, glyph in NAV:
            b = self.nav_buttons[key]
            b.setObjectName("nav_active" if key == self.page else "nav")
            b.setIcon(icon(glyph, TEAL if key == self.page else MUTED))
            b.style().unpolish(b)
            b.style().polish(b)
        body = QWidget()
        body.setObjectName("scroll_body")
        body.setLayoutDirection(RTL)
        v = vbox(body, (22, 15, 22, 15), 12)
        {k: getattr(self, k) for k, _, _ in NAV}[self.page](v)
        v.addStretch(1)
        self.scroll.setWidget(body)
        self.footer.setText(
            message
            or f"{self.db.settings()['building']}  •  {period_title(self.period)}  •  همه مبالغ به تومان"
        )

    def heading(
        self,
        v: QVBoxLayout,
        title: str,
        subtitle: str,
        actions: tuple[QWidget, ...] = (),
    ) -> None:
        h = QHBoxLayout()
        text = vbox(spacing=4)
        text.addWidget(label(title, 23, TEXT, True))
        sub = label(subtitle, 12, MUTED)
        sub.setWordWrap(True)
        text.addWidget(sub)
        h.addLayout(text, 1)
        for action in actions:
            h.addWidget(action)
        v.addLayout(h)

    def metrics(
        self, v: QVBoxLayout, items: Sequence[tuple[str, str, str, str, str]]
    ) -> None:
        h = QHBoxLayout()
        h.setSpacing(9)
        for item in items:
            h.addWidget(metric(*item), 1)
        v.addLayout(h)

    def dashboard(self, v: QVBoxLayout) -> None:
        s = self.db.summary(self.period)
        self.heading(
            v,
            "مدیریت مالی ساختمان",
            f"{self.db.settings()['building']}  •  {period_title(self.period)}",
        )
        self.metrics(
            v,
            [
                (
                    "مانده صندوق",
                    format_amount(s["cash"]),
                    "تا پایان دوره",
                    TEAL,
                    "wallet",
                ),
                (
                    "دریافت نقدی",
                    format_amount(s["receipts"]),
                    "بر اساس تاریخ واریز",
                    BLUE,
                    "chart",
                ),
                (
                    "بدهی واحدها",
                    format_amount(s["debt"]),
                    f"{as_fa(s['debtor_units'])} واحد بدهکار",
                    AMBER,
                    "clock",
                ),
                (
                    "هزینه ثبت‌شده",
                    format_amount(s["expenses"]),
                    f"{format_amount(s['paid'])} تومان پرداخت نقدی",
                    PURPLE,
                    "receipt",
                ),
            ],
        )
        data = self.db.ledger(self.period)
        h = QHBoxLayout()
        h.setSpacing(12)
        p, pv = panel("ریز حساب واحدها", "شارژ پایه و سهم هزینه‌ها برای دوره انتخابی")
        if data:
            rows = [
                [
                    as_fa(r["number"]),
                    *(
                        format_amount(int(r[k]))
                        for k in ("base", "share", "billed", "debt", "opening")
                    ),
                    status(r),
                ]
                for r in data[:6]
            ]
            mini = table(
                (
                    "واحد",
                    "شارژ پایه",
                    "سهم هزینه",
                    "جمع",
                    "مانده بدهی",
                    "مانده اول دوره",
                    "وضعیت",
                ),
                rows,
                min_height=88,
                status_col=6,
            )
            mini.verticalHeader().setDefaultSectionSize(27)
            mini.setFixedHeight(39 + 27 * len(rows))
            pv.addWidget(mini)
            pv.addWidget(
                button("مشاهده همه واحدها", lambda: self.go("income"), "receipt")
            )
        else:
            empty_hint(pv, "هنوز واحدی ندارید. برای شروع، اولین واحد را تعریف کنید.")
            pv.addWidget(button("افزودن واحد", self.unit_form, "plus", kind="primary"))
        h.addWidget(p, 3)
        c, cv = panel("وضعیت وصول شارژ", "مبالغ قابل وصول با احتساب مانده قبلی")
        due = s["collectible"]
        progress = QProgressBar()
        progress.setRange(0, 100)
        progress.setValue(round((due - s["debt"]) * 100 / due) if due else 0)
        progress.setTextVisible(False)
        progress.setFixedHeight(9)
        cv.addWidget(progress)
        cv.addWidget(
            label(
                f"{as_fa(s['settled_units'])} از {as_fa(s['billed_units'])} واحد تسویه شده",
                13,
                TEAL,
                True,
            )
        )
        cv.addWidget(label(f"بستانکاری: {format_amount(s['credit'])} تومان", 12, MUTED))
        cv.addWidget(label("مانده قابل وصول", 12, MUTED, True))
        cv.addWidget(label(format_amount(s["debt"]) + " تومان", 19, AMBER, True))
        cv.addStretch()
        h.addWidget(c, 1)
        v.addLayout(h)
        bottom = QHBoxLayout()
        bottom.setSpacing(12)
        trend, tv = panel(
            "روند مالی ماهانه", "سبز: دریافت نقدی   •   آبی: پرداخت نقدی   •   تومان"
        )
        months = recent_periods(self.period)
        series = []
        for m in months:
            sm = s if m == self.period else self.db.summary(m)
            series.append((m, sm["receipts"], sm["paid"]))
        tv.addWidget(Trend(series))
        bottom.addWidget(trend, 3)
        cat, catv = panel("دسته‌بندی هزینه‌ها")
        for k, n in CAT.items():
            b = button(n, lambda key=k: self.open_expenses(key), "receipt")
            b.setFixedHeight(30)
            catv.addWidget(b)
        bottom.addWidget(cat, 1)
        v.addLayout(bottom)

    def open_expenses(self, category: str | None = None) -> None:
        self.category = category
        self.go("expenses")

    def units(self, v: QVBoxLayout) -> None:
        units = self.db.units()
        self.heading(
            v,
            "واحدها و ساکنان",
            "تعریف شماره واحد، متراژ، مالک و مستأجر",
            (button("افزودن واحد", self.unit_form, "plus", kind="primary"),),
        )
        active = [r for r in units if r["active"]]
        self.metrics(
            v,
            [
                (
                    "تعداد واحدها",
                    as_fa(len(units)),
                    "همه واحدهای تعریف‌شده",
                    TEAL,
                    "building",
                ),
                (
                    "دارای ساکن",
                    as_fa(sum(r["occupancy"] != "vacant" for r in active)),
                    "واحدهای فعال",
                    BLUE,
                    "building",
                ),
                (
                    "واحد خالی",
                    as_fa(sum(r["occupancy"] == "vacant" for r in active)),
                    "بدون تعداد نفرات",
                    AMBER,
                    "clock",
                ),
            ],
        )
        p, pv = panel("فهرست واحدها", "برای ویرایش روی ردیف دوبار کلیک کنید.")
        tools = QHBoxLayout()
        q = line(self.unit_query, "جستجوی شماره، نام یا تلفن")
        state = combo(
            [("همه وضعیت‌ها", "all"), ("فعال", "active"), ("غیرفعال", "inactive")]
            + [(n, k) for k, n in OCCUPANCY.items()],
            self.unit_status,
        )
        tools.addWidget(q, 3)
        tools.addWidget(state, 1)
        pv.addLayout(tools)
        rows = []
        grid = table(
            ("واحد", "طبقه", "متراژ", "نفرات", "مالک", "مستأجر", "نوع سکونت", "وضعیت"),
            [],
        )

        def draw() -> None:
            self.unit_query = q.text()
            self.unit_status = str(state.currentData())
            search = self.unit_query.strip().casefold()
            rows.clear()
            for u in units:
                st = self.unit_status
                if (
                    (st == "active" and not u["active"])
                    or (st == "inactive" and u["active"])
                    or (st in OCCUPANCY and u["occupancy"] != st)
                ):
                    continue
                joined = " ".join(
                    (
                        as_fa(u["number"]),
                        u["number"],
                        u["owner"],
                        u["tenant"],
                        u["phone"],
                    )
                ).casefold()
                if search and search not in joined:
                    continue
                rows.append(u)
            new = table(
                (
                    "واحد",
                    "طبقه",
                    "متراژ",
                    "نفرات",
                    "مالک",
                    "مستأجر",
                    "نوع سکونت",
                    "وضعیت",
                ),
                [
                    [
                        as_fa(r["number"]),
                        as_fa(r["floor"]) or "—",
                        as_fa(f"{r['area'] / 100:g}"),
                        as_fa(r["people"]),
                        r["owner"] or "—",
                        r["tenant"] or "—",
                        OCCUPANCY[r["occupancy"]],
                        "فعال" if r["active"] else "غیرفعال",
                    ]
                    for r in rows
                ],
                status_col=7,
            )
            nonlocal grid
            pv.replaceWidget(grid, new)
            grid.deleteLater()
            grid = new
            new.cellDoubleClicked.connect(lambda row, _: self.unit_form(rows[row]))

        def edit() -> None:
            picked = selection(grid, rows)
            if picked is not None:
                self.unit_form(picked)
            else:
                notice(self, "یک واحد از جدول انتخاب کنید.")

        pv.addWidget(grid)
        q.textChanged.connect(draw)
        state.activated.connect(draw)
        draw()
        pv.addWidget(button("ویرایش واحد انتخاب‌شده", edit, "building"))
        if not units:
            empty_hint(
                pv,
                "فهرست خالی است. اطلاعات واقعی ساختمان را با «افزودن واحد» ثبت کنید.",
            )
        v.addWidget(p)

    def income(self, v: QVBoxLayout) -> None:
        s = self.db.summary(self.period)
        self.heading(
            v,
            "شارژ و دریافتی‌ها",
            "صدور شارژ، ثبت پرداخت و مشاهده بدهی و بستانکاری",
            (
                button("صدور شارژ", self.issue_form, "receipt"),
                button(
                    "ثبت دریافت", lambda: self.receipt_form(), "plus", kind="primary"
                ),
            ),
        )
        self.metrics(
            v,
            [
                (
                    "جمع مطالبه",
                    format_amount(s["billed"]),
                    "شارژ و سهم هزینه",
                    BLUE,
                    "receipt",
                ),
                (
                    "دریافت تخصیصی",
                    format_amount(s["received"]),
                    "مجموع واریزی برای دوره",
                    TEAL,
                    "wallet",
                ),
                (
                    "مانده بدهی",
                    format_amount(s["debt"]),
                    "بدون کسر بستانکاری دیگر واحدها",
                    AMBER,
                    "clock",
                ),
                (
                    "بستانکاری",
                    format_amount(s["credit"]),
                    "بستانکاری پایان دوره",
                    PURPLE,
                    "chart",
                ),
            ],
        )
        p, pv = panel(
            "صورتحساب واحدها",
            "مانده ابتدای دوره: مثبت = بدهی و منفی = بستانکاری. مانده پایان دوره به ماه بعد منتقل می‌شود.",
        )
        state = combo(
            [
                (n, n)
                for n in [
                    "همه",
                    "تسویه",
                    "بدهکار",
                    "پرداخت ناقص",
                    "بستانکار",
                    "بدون صورتحساب",
                ]
            ],
            self.income_filter if self.income_filter != "all" else "همه",
        )
        h = QHBoxLayout()
        h.addWidget(state)
        h.addStretch()
        pv.addLayout(h)

        def change_state() -> None:
            self.income_filter = str(state.currentData())
            self.refresh()

        state.activated.connect(change_state)
        active = str(state.currentData())
        rows = [
            r
            for r in self.db.ledger(self.period)
            if active == "همه" or status(r) == active
        ]
        self.grid = table(
            (
                "واحد",
                "شارژ پایه",
                "سهم هزینه",
                "جمع مطالبه",
                "دریافتی",
                "بدهی",
                "بستانکاری",
                "مانده اول دوره",
                "وضعیت",
            ),
            [
                [
                    as_fa(r["number"]),
                    *(
                        format_amount(int(r[k]))
                        for k in (
                            "base",
                            "share",
                            "billed",
                            "received",
                            "debt",
                            "credit",
                            "opening",
                        )
                    ),
                    status(r),
                ]
                for r in rows
            ],
            min_height=203,
            status_col=8,
        )
        pv.addWidget(self.grid)
        self.grid.cellDoubleClicked.connect(
            lambda row, _: self.receipt_form(int(rows[row]["id"]))
        )
        pv.addWidget(
            button(
                "ثبت دریافت برای واحد انتخاب‌شده",
                lambda: (
                    self.receipt_form(int(rows[self.grid.currentRow()]["id"]))
                    if self.grid.currentRow() >= 0
                    else self.receipt_form()
                ),
                "plus",
            )
        )
        if not rows:
            empty_hint(pv, "برای این فیلتر صورتحسابی وجود ندارد.")
        v.addWidget(p)
        history, hv = panel(
            "تاریخچه دریافت‌ها", "تاریخ واقعی واریز، روش دریافت و شناسه پیگیری"
        )
        unit_list = [("همه واحدها", None)] + [
            (f"واحد {as_fa(r['number'])}", r["id"]) for r in self.db.units()
        ]
        pick = combo(unit_list, self.history_unit)
        hh = QHBoxLayout()
        hh.addWidget(pick)
        hh.addStretch()
        hv.addLayout(hh)

        def change_unit() -> None:
            self.history_unit = pick.currentData()
            self.refresh()

        pick.activated.connect(change_unit)
        rr = self.db.receipts(self.period, self.history_unit)
        if rr:
            hv.addWidget(
                table(
                    ("واحد", "تاریخ دریافت", "مبلغ", "روش", "کد پیگیری", "یادداشت"),
                    [
                        [
                            as_fa(r["number"]),
                            jalali(r["received_on"]),
                            format_amount(r["amount"]),
                            PAYMENT_METHODS.get(r["method"], r["method"]),
                            r["reference"] or "—",
                            r["note"] or "—",
                        ]
                        for r in rr
                    ],
                    min_height=150,
                )
            )
        else:
            empty_hint(hv, "هنوز دریافتی برای این دوره ثبت نشده است.")
        v.addWidget(history)

    def expenses(self, v: QVBoxLayout) -> None:
        self.heading(
            v,
            "هزینه‌ها",
            "قبوض، تعمیرات، نظافت و خدمات؛ همراه با روش تقسیم و وضعیت پرداخت",
            (button("ثبت هزینه", self.expense_form, "plus", kind="primary"),),
        )
        filters = QHBoxLayout()
        filters.setSpacing(6)
        for key, n in [(None, "همه هزینه‌ها"), *CAT.items()]:
            filters.addWidget(
                button(
                    n,
                    lambda k=key: self.open_expenses(k),
                    kind="nav_active" if key == self.category else "",
                )
            )
        filters.addStretch()
        v.addLayout(filters)
        rows = self.db.expenses(self.period, self.category)
        self.metrics(
            v,
            [
                (
                    "جمع هزینه انتخابی",
                    format_amount(sum(r["amount"] for r in rows)),
                    "تومان",
                    TEAL,
                    "wallet",
                ),
                (
                    "تعداد اسناد",
                    as_fa(len(rows)),
                    "در دوره و گروه انتخاب‌شده",
                    BLUE,
                    "receipt",
                ),
                (
                    "مانده پرداخت‌نشده",
                    format_amount(sum(r["amount"] for r in rows if not r["paid_on"])),
                    "تعهد ثبت شده",
                    AMBER,
                    "clock",
                ),
            ],
        )
        h = QHBoxLayout()
        h.setSpacing(12)
        p, pv = panel(
            "سوابق هزینه", "برای مشاهده سهم‌های تخصیص‌یافته، روی یک ردیف دوبار کلیک کنید."
        )
        grid = table(
            ("تاریخ هزینه", "عنوان", "دسته", "مبلغ", "روش تقسیم", "وضعیت"),
            [
                [
                    jalali(r["incurred_on"]),
                    r["title"],
                    CAT[r["category"]],
                    format_amount(r["amount"]),
                    METHODS[r["allocation"]],
                    "پرداخت شد" if r["paid_on"] else "پرداخت نشده",
                ]
                for r in rows
            ],
            status_col=5,
        )
        pv.addWidget(grid)

        def chosen(action: Callable[[sqlite3.Row], None]) -> None:
            found = selection(grid, rows)
            if found is None:
                notice(self, "ابتدا یک ردیف هزینه انتخاب کنید.")
            else:
                action(found)

        def details(r: sqlite3.Row) -> None:
            parts = self.db.expense_shares(r["id"])
            allocated = "\n".join(
                f"واحد {as_fa(s['number'])}: {format_amount(s['amount'])} تومان"
                for s in parts
            )
            notice(
                self,
                f"{r['title']} • {format_amount(r['amount'])} تومان\n"
                f"تاریخ پرداخت: {jalali(r['paid_on'] or '')}\nمرجع: {r['reference'] or '—'}\n"
                f"پیوست: {display_attachment(self.db, r['attachment'])}\nیادداشت: {r['note'] or '—'}\n\nسهم‌ها:\n{allocated}",
            )

        grid.cellDoubleClicked.connect(lambda row, _: details(rows[row]))
        actions = QHBoxLayout()
        actions.addWidget(button("جزئیات و سهم‌ها", lambda: chosen(details), "receipt"))
        actions.addWidget(
            button("ثبت پرداخت هزینه", lambda: chosen(self.settle_expense), "wallet")
        )
        actions.addStretch()
        pv.addLayout(actions)
        if not rows:
            empty_hint(pv, "برای این دوره و دسته هنوز هزینه‌ای ثبت نشده است.")
        h.addWidget(p, 3)
        side, sv = panel("خلاصه دسته‌بندی", "مبالغ ثبت‌شده همین دوره")
        all_rows = self.db.expenses(self.period)
        for key, text in CAT.items():
            sv.addWidget(label(text, 12, MUTED))
            sv.addWidget(
                label(
                    format_amount(
                        sum(r["amount"] for r in all_rows if r["category"] == key)
                    )
                    + " تومان",
                    14,
                    TEXT,
                    True,
                )
            )
        sv.addStretch()
        h.addWidget(side, 1)
        v.addLayout(h)

    def reports(self, v: QVBoxLayout) -> None:
        self.heading(
            v, "گزارش‌ها و خروجی‌ها", "گزارش‌های دوره‌ای بر اساس دفتر واقعی ساختمان"
        )
        p, pv = panel()
        controls = QHBoxLayout()
        kind = combo(((n, k) for k, n in REPORT_TYPES.items()), self.report_kind)
        unit = combo(
            [("همه واحدها", None)]
            + [(f"واحد {as_fa(r['number'])}", r["id"]) for r in self.db.units()],
            self.report_unit,
        )
        unit.setEnabled(self.report_kind in ("unit", "debtors"))
        controls.addWidget(kind)
        controls.addWidget(unit)
        controls.addStretch()

        def change() -> None:
            self.report_kind = str(kind.currentData())
            self.report_unit = unit.currentData()
            self.refresh()

        kind.activated.connect(change)
        unit.activated.connect(change)
        report = make_report(self.db, self.period, self.report_kind, self.report_unit)

        def save(ext: str) -> None:
            choices = {
                "xlsx": "Excel (*.xlsx)",
                "pdf": "PDF (*.pdf)",
                "png": "PNG (*.png)",
            }
            name, _ = QFileDialog.getSaveFileName(
                self,
                "ذخیره گزارش",
                f"Parsis7-{self.period}-{self.report_kind}.{ext}",
                choices[ext],
            )
            if not name:
                return
            target = Path(name)
            if target.suffix.lower() != "." + ext:
                target = target.with_suffix("." + ext)
                if target.exists():
                    notice(
                        self,
                        "فایلی با این نام وجود دارد. نام دیگری انتخاب کنید.",
                        error=True,
                    )
                    return
            try:
                export_report(report, target)
            except (ValidationError, OSError) as exc:
                notice(
                    self,
                    str(exc)
                    if isinstance(exc, ValidationError)
                    else "ذخیره گزارش ممکن نشد.",
                    error=True,
                )
            else:
                self.footer.setText(f"گزارش ذخیره شد: {target.name}")

        for ext, text in [("xlsx", "Excel"), ("pdf", "PDF"), ("png", "تصویر")]:
            controls.addWidget(button(text, lambda e=ext: save(e), "download"))
        pv.addLayout(controls)
        v.addWidget(p)
        result, rv = panel(report.title, report.subtitle)
        if report.rows:
            rv.addWidget(
                table(
                    report.headers,
                    [[display(x) for x in row] for row in report.rows],
                    min_height=300,
                )
            )
        else:
            empty_hint(rv, "اطلاعاتی برای این گزارش و فیلتر ثبت نشده است.")
        v.addWidget(result)

    def settings(self, v: QVBoxLayout) -> None:
        self.heading(v, "تنظیمات", "مشخصات ساختمان، پیش‌فرض مالی و نسخه پشتیبان")
        s = self.db.settings()
        p, pv = panel(
            "مشخصات ساختمان و پیش‌فرض‌ها",
            "نام ساختمان در گزارش و داشبورد نمایش داده می‌شود.",
        )
        fields = {
            k: line(
                format_amount(int(s[k])) if k in ("charge", "opening_cash") else s[k]
            )
            for k in (
                "building",
                "manager",
                "phone",
                "address",
                "charge",
                "opening_cash",
            )
        }
        method = combo(((n, k) for k, n in METHODS.items()), s["allocation"])
        names = [
            ("نام ساختمان", "building"),
            ("نام مدیر", "manager"),
            ("تلفن", "phone"),
            ("نشانی", "address"),
            ("شارژ پیش‌فرض (تومان)", "charge"),
            ("مانده آغازین صندوق (تومان)", "opening_cash"),
        ]
        grid = QGridLayout()
        grid.setSpacing(12)
        for i, (title, k) in enumerate(names):
            grid.addWidget(field(title, fields[k]), i // 2, i % 2)
        grid.addWidget(field("روش پیش‌فرض تقسیم", method), 3, 0)
        grid.addWidget(label("تقویم: شمسی   |   واحد پول: تومان", 12, MUTED), 3, 1)
        pv.addLayout(grid)

        def save() -> None:
            try:
                self.db.save_settings(
                    {
                        **{k: w.text() for k, w in fields.items()},
                        "allocation": str(method.currentData()),
                    }
                )
            except ValidationError as exc:
                notice(self, str(exc), error=True)
            except sqlite3.Error:
                log.exception("Settings write failed")
                notice(self, "ذخیره تنظیمات ممکن نشد.", error=True)
            else:
                self.refresh("تنظیمات ذخیره شدند.")

        pv.addWidget(button("ذخیره تغییرات", save, kind="primary"))
        v.addWidget(p)
        backup, bv = panel(
            "پشتیبان‌گیری و بازیابی",
            "نسخه پشتیبان ZIP شامل پایگاه و فایل‌های رسید است. نسخه بازیابی اطلاعات فعلی قبل از جایگزینی نگه داشته می‌شود.",
        )
        b = QHBoxLayout()
        b.addWidget(button("پشتیبان‌گیری دستی", self.backup_dialog, "download"))
        b.addWidget(button("بازیابی از پشتیبان", self.restore_dialog, "wallet"))
        b.addStretch()
        bv.addLayout(b)
        v.addWidget(backup)
