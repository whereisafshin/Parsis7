# Parsis7 MVP implementation plan

**Goal:** A real single-building offline Qt Widgets expense manager following the approved 13-screen white/emerald Parsis7 design.
**Architecture:** Keep accounting, storage, exports, and Qt presentation separate. All writes use SQLite transactions, with integer toman, independently dated receipts/payments, immutable issued charges/allocations, and Gregorian event dates displayed in Jalali.
**Stack:** Python 3.13, SQLite, PySide6, jdatetime, openpyxl. No network/service dependency.
**Design source:** Parsis7_UI_Designs/screens and preview_all.py. Preserve all pre-existing previews.

1. Define accounting, storage, and boundary tests. Implement deterministic allocation, period validation, unit/settings CRUD, charge issuance, receipts/credits, classified expense splits, paid/unpaid cash flow, backup and restore.
2. Build reports and safe exports (XLSX/PDF/PNG). Verify amounts, report filters and escaping on synthetic data.
3. Replace sample-only interactions with functional Qt pages and forms. Start empty, route to each approved section, and build a file-based backup/restore workflow with a recovery copy.
4. Add the Windows launch and VS Code entry. Run the entire test suite, the Qt smoke test with a temporary database, and capture rendered evidence.

**Accounting decisions:** Each expense is charged to its selected financial period once and affects cash only when paid. Receipts are assigned to a unit/period; a surplus is reported as credit and is not automatically moved between periods. Monthly charge issuance is idempotent without rewriting history. Vacancy and inactive status are distinct; vacancy counts for equal/area but may have zero people. Largest-remainder allocation breaks ties by unit ID. Cash is opening balance + receipts through the selected cutoff − actual expenses paid through it. Empty production databases never contain demonstration data.
