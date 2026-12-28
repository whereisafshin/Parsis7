"""Period reports and local, Unicode-safe document exports."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from PySide6.QtCore import QMarginsF
from PySide6.QtGui import (
    QColor,
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QPdfWriter,
    QTextDocument,
)

from .core import CAT, Store, ValidationError, as_fa, format_amount, period_title


@dataclass(frozen=True, slots=True)
class Report:
    title: str
    subtitle: str
    headers: tuple[str, ...]
    rows: tuple[tuple[str | int, ...], ...]


REPORT_TYPES = {
    "monthly": "گزارش ماهانه ساختمان",
    "unit": "ریز حساب واحدها",
    "debtors": "فهرست بدهکاران",
    "expenses": "هزینه‌ها به تفکیک دسته",
    "cash": "گزارش صندوق",
}


def make_report(
    db: Store, period: str, kind: str, unit_id: int | None = None
) -> Report:
    if kind not in REPORT_TYPES:
        raise ValidationError("نوع گزارش معتبر نیست.")
    subtitle = f"{db.settings()['building']}  |  {period_title(period)}  |  تومان"
    if kind in ("unit", "debtors"):
        ledger = db.ledger(period, unit_id)
        if kind == "debtors":
            ledger = [r for r in ledger if int(r["debt"]) > 0]
        headers = (
            "واحد",
            "شارژ پایه",
            "سهم هزینه",
            "جمع مطالبه",
            "دریافت تخصیصی",
            "بدهی",
            "بستانکاری",
            "مانده ابتدای دوره (+ بدهی، − بستانکاری)",
        )
        fields = (
            "number",
            "base",
            "share",
            "billed",
            "received",
            "debt",
            "credit",
            "opening",
        )
        rows = tuple(tuple(r[k] for k in fields) for r in ledger)
    elif kind == "expenses":
        amounts = dict.fromkeys(CAT, 0)
        for e in db.expenses(period):
            amounts[e["category"]] += e["amount"]
        headers = ("دسته هزینه", "مبلغ ثبت شده")
        rows = tuple((CAT[k], v) for k, v in amounts.items()) + (
            ("جمع هزینه‌ها", sum(amounts.values())),
        )
    else:
        s = db.summary(period)
        headers = ("شرح", "مبلغ")
        if kind == "cash":
            rows = (
                ("دریافت نقدی دوره", s["receipts"]),
                ("پرداخت نقدی دوره", s["paid"]),
                ("خالص گردش نقدی دوره", s["receipts"] - s["paid"]),
                ("مانده صندوق تا پایان دوره", s["cash"]),
            )
        else:
            rows = (
                ("بدهی ابتدای دوره", s["opening_debt"]),
                ("بستانکاری ابتدای دوره", s["opening_credit"]),
                ("جمع صورتحساب دوره", s["billed"]),
                ("دریافت تخصیصی به صورتحساب‌ها", s["received"]),
                ("بدهی واحدها", s["debt"]),
                ("بستانکاری واحدها", s["credit"]),
                ("هزینه ثبت شده در دوره", s["expenses"]),
                ("دریافت نقدی دوره", s["receipts"]),
                ("هزینه پرداخت شده در دوره", s["paid"]),
                ("مانده صندوق تا پایان دوره", s["cash"]),
            )
    return Report(REPORT_TYPES[kind], subtitle, headers, rows)


def display(value: str | int) -> str:
    return format_amount(value) if isinstance(value, int) else as_fa(value)


def report_html(report: Report) -> str:
    headers = "".join(
        f'<th bgcolor="#e4f2eb" style="color:#146352">{escape(h)}</th>'
        for h in report.headers
    )
    body = "".join(
        f'<tr bgcolor="{"#f3f7f5" if i % 2 else "#ffffff"}">'
        + "".join(f"<td>{escape(display(v))}</td>" for v in row)
        + "</tr>"
        for i, row in enumerate(report.rows)
    )
    if not body:
        body = f'<tr><td colspan="{len(report.headers)}">اطلاعاتی برای نمایش وجود ندارد.</td></tr>'
    return f"""<html dir="rtl"><body style="font-family:Tahoma;font-size:11pt;color:#23322f">
    <div dir="rtl" style="text-align:right"><h2>{escape(report.title)}</h2><p>{escape(report.subtitle)}</p>
    <table width="100%" align="right" cellspacing="0" cellpadding="8" dir="rtl">
    <thead><tr>{headers}</tr></thead><tbody>{body}</tbody></table></div></body></html>"""


def export_report(report: Report, path: Path) -> None:
    """Write an export selected by the user; keep numeric Excel values numeric."""
    path = Path(path)
    extension = path.suffix.lower()
    if extension == ".xlsx":
        book = Workbook()
        try:
            ws = book.active
            ws.title = "Parsis7"
            ws.sheet_view.rightToLeft = True
            ws.append([report.title])
            ws.append([report.subtitle])
            ws.append(list(report.headers))
            for row in report.rows:
                ws.append(list(row))
            for row in ws.iter_rows():
                for cell in row:
                    cell.alignment = Alignment(horizontal="right")
                    if isinstance(cell.value, str):
                        cell.data_type = "s"
                    if type(cell.value) is int:
                        cell.number_format = "#,##0"
            for cell in ws[3]:
                cell.fill = PatternFill("solid", fgColor="117C67")
                cell.font = Font(color="FFFFFF", bold=True)
                ws.column_dimensions[cell.column_letter].width = 25
            ws.freeze_panes = "A4"
            ws.auto_filter.ref = ws.dimensions.replace("A1", "A3")
            book.save(path)
        finally:
            book.close()
        return
    doc = QTextDocument()
    doc.setDocumentMargin(18)
    doc.setHtml(report_html(report))
    if extension == ".pdf":
        writer = QPdfWriter(str(path))
        writer.setResolution(96)
        writer.setPageLayout(
            QPageLayout(
                QPageSize(QPageSize.PageSizeId.A4),
                QPageLayout.Orientation.Landscape,
                QMarginsF(10, 10, 10, 10),
            )
        )
        writer.setTitle(report.title)
        doc.print_(writer)
        if not path.is_file() or not path.stat().st_size:
            raise OSError("PDF output was not written")
    elif extension == ".png":
        doc.setTextWidth(1240)
        height = int(doc.size().height()) + 4
        if height > 30000:
            raise ValidationError(
                "این گزارش برای تصویر بیش از حد طولانی است؛ PDF یا Excel را انتخاب کنید."
            )
        image = QImage(1240, height, QImage.Format.Format_RGB32)
        image.fill(QColor("#FFFFFF"))
        painter = QPainter(image)
        try:
            doc.drawContents(painter)
        finally:
            painter.end()
        if not image.save(str(path), "PNG"):
            raise OSError("PNG output was not written")
    else:
        raise ValidationError("فرمت گزارش باید Excel، PDF یا PNG باشد.")
