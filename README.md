# Parsis7 — Building Expense Manager

Offline Windows desktop application for one building. Persian RTL interface, Jalali calendar, and integer toman accounting. The dashboard screenshot below uses exclusively fictional data.

![Parsis7 fictional demo dashboard](docs/demo-dashboard.png)

## Start

For the standalone Windows build, open **dist\Parsis7\Parsis7.exe**. Keep the entire Parsis7 folder, including _internal, together; no Python installation is needed on the destination Windows x64 computer. This is a portable folder, not an installer. If a ZIP is supplied, extract the complete folder first.

For source development, double-click **Run-Parsis7.cmd**, or open this project in VS Code and press F5 using **Parsis7: Run desktop app**. The existing .venv is used. To recreate it, use Python 3.13 and requirements.txt. To rebuild the EXE, install requirements-build.txt into the same virtual environment, then run Build-Parsis7.ps1.

The application starts empty. Add real units, choose the financial period, issue monthly base charges, and record receipts and expenses. The database is stored in **%LOCALAPPDATA%\Parsis7\parsis7.sqlite3**, outside the source tree. No network or account is required.

## Fictional demo

Double-click **Run-Parsis7-Demo.cmd**, or run `python main.py --demo`. A clearly labeled, disposable demonstration opens with eight entirely fictional units and three Jalali financial periods (1405-08 through 1405-10), expenses, receipts, late payments, debt and credit. Each launch regenerates an isolated temporary database; changes are discarded when the window closes. No real records are read or written.

The repository includes the deterministic fixture `demo/parsis7-demo.sqlite3`, generated with `python -m parsis7.demo demo/parsis7-demo.sqlite3` (generator refuses to overwrite existing files). The fixture is entirely synthetic; do not replace it with a real database.

## Accounting

- Base charges are issued once per unit and period. Repeat issuance only adds newly eligible units and never silently changes prior charges.
- Expenses are apportioned exactly once by equal share, people, area or manual shares. Largest remainder distributes fractional toman deterministically by unit ID.
- Each unit's signed opening balance is its cumulative previous-period billed amounts minus assigned receipts. Positive is debt; negative is credit. Add current-period charges and expenses and subtract assigned receipts to calculate closing debt or credit. Credits never offset another unit's debt. Backdated records recalculate later periods.
- Actual cash is determined separately from actual receipt and expense payment dates; assigning a late receipt to a prior financial period does not move cash to that earlier month.
- Expense settlement is full payment. Reversal journals and automatic recurring billing are not implemented. Monthly issuance is explicitly user-triggered.
- Reports are available in Excel, PDF, and PNG. Choose PDF or Excel for very long reports.

## Receipt files and backups

Selected expense receipts are copied into the local managed attachments folder with a hash and original-name-derived file identifier; they no longer require the original source. A single-file 100 MiB limit and package 1 GiB limit keep file operations bounded. Files are private local data, not encrypted.

Use **Settings > Backup** to save a ZIP containing a consistent database snapshot, managed receipt bytes, and integrity manifest. Legacy receipt paths are included when readable; unavailable legacy files are flagged. Restore verifies archive names, checksums, database identity and attachment references before changing the active DB. Restoring retains a complete recovery ZIP and legacy DB recovery snapshot. Existing managed receipt files are immutable; original data and file references are not deleted on a failed restore. Older DB-only backups can still be opened, but they may lack receipt bytes. Preserve the recovery backups securely.

## Verification

From PowerShell:
- .\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
- .\Run-Parsis7.cmd --smoke-test
- .\dist\Parsis7\Parsis7.exe --smoke-test --capture PATH

Use --database FILE for a separate test database. Do not share your real database, receipt files or backups publicly.
