"""Managed receipt files and verified portable backup packages."""

from __future__ import annotations

from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import shutil
import sqlite3
import stat
from tempfile import TemporaryDirectory, NamedTemporaryFile
from uuid import uuid4
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from .core import Store, ValidationError

LIMIT = 100 * 1024**2
TOTAL = 1024**3
PREFIX = "managed:"


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def valid_name(name: str) -> bool:
    return bool(
        re.fullmatch(r"[0-9a-f]{64}-[\w.-]{1,140}", name)
    ) and not name.endswith(".")


def receipt_dir(db: Store) -> Path:
    folder = db.path.parent / "attachments"
    if folder.exists() and (
        folder.is_symlink() or folder.resolve().parent != db.path.parent
    ):
        raise ValidationError("مسیر پیوست‌ها معتبر نیست.")
    return folder


def attachment_path(db: Store, reference: str) -> Path:
    if reference.startswith(PREFIX):
        name = reference[len(PREFIX) :]
        if not valid_name(name):
            raise ValidationError("شناسه پیوست نامعتبر است.")
        path = receipt_dir(db) / name
        if path.is_symlink() or path.resolve().parent != receipt_dir(db).resolve():
            raise ValidationError("مسیر پیوست نامعتبر است.")
        return path
    return Path(reference)


def install_file(db: Store, source: Path, name: str) -> Path:
    if not valid_name(name) or digest(source) != name[:64]:
        raise ValidationError("صحت فایل پیوست تأیید نشد.")
    dest = attachment_path(db, PREFIX + name)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        if not dest.is_file() or digest(dest) != name[:64]:
            raise ValidationError("فایل پیوست موجود آسیب دیده است.")
        return dest
    with NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        shutil.copyfile(source, tmp)
        if digest(tmp) != name[:64]:
            raise ValidationError("فایل پیوست هنگام کپی تغییر کرد.")
        if dest.exists():
            if digest(dest) != name[:64]:
                raise ValidationError("تداخل فایل پیوست.")
        else:
            tmp.rename(dest)
        return dest
    finally:
        tmp.unlink(missing_ok=True)


def manage_attachment(db: Store, reference: str) -> str:
    if not reference.strip():
        return ""
    path = Path(reference)
    if reference.startswith(PREFIX):
        raise ValidationError("مسیر فایل اصلی را انتخاب کنید.")
    if not path.is_file() or path.stat().st_size > LIMIT:
        raise ValidationError("فایل پیوست موجود نیست یا بیشتر از ۱۰۰ مگابایت است.")
    basename = (
        re.sub(r"[^\w.-]", "_", path.name).strip(".")[:140].rstrip(".") or "receipt"
    )
    name = digest(path) + "-" + basename
    install_file(db, path, name)
    return PREFIX + name


def display_attachment(db: Store, reference: str) -> str:
    if not reference:
        return "—"
    try:
        path = attachment_path(db, reference)
        name = path.name[65:] if reference.startswith(PREFIX) else path.name
        return f"{name} | {path}" if path.is_file() else f"{name} (فایل موجود نیست)"
    except (ValidationError, OSError):
        return "فایل پیوست نامعتبر یا در دسترس نیست."


def full_backup(db: Store, destination: Path) -> int:
    """Create an archive containing snapshot and verified attachments; return missing legacy count."""
    dest = Path(destination).resolve()
    if dest.exists() or dest == db.path:
        raise ValidationError("نام تازه‌ای برای نسخه پشتیبان انتخاب کنید.")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory() as folder:
        snap = Path(folder) / "data.sqlite3"
        db.backup(snap)
        entries: dict[str, Path] = {}
        missing = 0
        with closing(sqlite3.connect(snap)) as con, con:
            for expense_id, ref in con.execute(
                "SELECT id,attachment FROM expenses WHERE attachment<>''"
            ).fetchall():
                src = attachment_path(db, ref)
                if not src.is_file():
                    if ref.startswith(PREFIX):
                        raise ValidationError("یکی از پیوست‌های مدیریت‌شده موجود نیست.")
                    missing += 1
                    continue
                if src.stat().st_size > LIMIT:
                    raise ValidationError("حجم پیوست بیش از حد مجاز است.")
                if ref.startswith(PREFIX):
                    name = src.name
                    if digest(src) != name[:64]:
                        raise ValidationError("پیوست مدیریت‌شده آسیب دیده است.")
                else:
                    basename = (
                        re.sub(r"[^\w.-]", "_", src.name).strip(".")[:140].rstrip(".")
                        or "receipt"
                    )
                    name = digest(src) + "-" + basename
                    con.execute(
                        "UPDATE expenses SET attachment=? WHERE id=?",
                        (PREFIX + name, expense_id),
                    )
                target = Path(folder) / name
                if not target.exists():
                    shutil.copyfile(src, target)
                if digest(target) != name[:64]:
                    raise ValidationError("پیوست هنگام ایجاد پشتیبان تغییر کرد.")
                entries["attachments/" + name] = target
        entries["data.sqlite3"] = snap
        if sum(p.stat().st_size for p in entries.values()) > TOTAL:
            raise ValidationError("حجم نسخه پشتیبان بیش از یک گیگابایت است.")
        manifest = {
            "version": 1,
            "missing_legacy": missing,
            "sha256": {k: digest(p) for k, p in entries.items()},
        }
        with NamedTemporaryFile(dir=dest.parent, delete=False) as handle:
            tmp = Path(handle.name)
        try:
            with ZipFile(tmp, "w", ZIP_DEFLATED) as z:
                for name, p in entries.items():
                    z.write(p, name)
                z.writestr("manifest.json", json.dumps(manifest))
            if dest.exists():
                raise ValidationError("نسخه پشتیبان از قبل وجود دارد.")
            tmp.rename(dest)
        finally:
            tmp.unlink(missing_ok=True)
    return missing


def full_restore(db: Store, source: Path) -> tuple[Path, int]:
    """Validate all archive bytes; install immutable files before replacing DB.

    Existing files remain untouched, so failed restores cannot invalidate current references.
    """
    source = Path(source)
    if source.suffix.lower() != ".zip":
        db.validate_backup(source)
        recovery = db.path.parent / "backups" / f"before-restore-{uuid4().hex}.zip"
        full_backup(db, recovery)
        db.restore(source)
        return recovery, sum(
            not attachment_path(db, r["attachment"]).is_file()
            for p in db.periods()
            for r in db.expenses(p)
            if r["attachment"]
        )
    with TemporaryDirectory() as folder:
        staging = Path(folder)
        try:
            with ZipFile(source) as z:
                infos = z.infolist()
                names = [i.filename for i in infos]
                if (
                    len(names) != len(set(names))
                    or len(names) > 10000
                    or sum(i.file_size for i in infos) > TOTAL
                ):
                    raise ValidationError("ساختار نسخه پشتیبان نامعتبر است.")
                for i in infos:
                    if (
                        i.filename not in ("manifest.json", "data.sqlite3")
                        and not (
                            i.filename.startswith("attachments/")
                            and valid_name(i.filename[12:])
                        )
                    ) or stat.S_ISLNK(i.external_attr >> 16):
                        raise ValidationError("مسیر نامعتبر در نسخه پشتیبان.")
                if (
                    "manifest.json" not in names
                    or "data.sqlite3" not in names
                    or z.getinfo("manifest.json").file_size > 2 * 1024**2
                ):
                    raise ValidationError("نسخه پشتیبان ناقص است.")
                manifest = json.loads(z.read("manifest.json"))
                checks = manifest["sha256"]
                if manifest["version"] != 1 or set(checks) != set(names) - {
                    "manifest.json"
                }:
                    raise ValidationError("فهرست فایل‌ها مطابقت ندارد.")
                paths = {}
                for name, hashvalue in checks.items():
                    info = z.getinfo(name)
                    if name.startswith("attachments/") and (
                        info.file_size > LIMIT or hashvalue != name[12:76]
                    ):
                        raise ValidationError("پیوست نسخه پشتیبان نامعتبر است.")
                    target = staging / (name.split("/")[-1])
                    with z.open(info) as src, target.open("wb") as out:
                        shutil.copyfileobj(src, out)
                    if digest(target) != hashvalue:
                        raise ValidationError("صحت نسخه پشتیبان تأیید نشد.")
                    paths[name] = target
                snap = paths["data.sqlite3"]
                db.validate_backup(snap)
                with closing(sqlite3.connect(snap)) as con:
                    refs = [
                        r[0]
                        for r in con.execute(
                            "SELECT attachment FROM expenses WHERE attachment<>''"
                        )
                    ]
                needed = {
                    "attachments/" + r[len(PREFIX) :]
                    for r in refs
                    if r.startswith(PREFIX)
                }
                if needed != set(paths) - {"data.sqlite3"} or manifest[
                    "missing_legacy"
                ] != sum(not r.startswith(PREFIX) for r in refs):
                    raise ValidationError(
                        "پیوست‌ها با پایگاه نسخه پشتیبان مطابقت ندارند."
                    )
        except (
            BadZipFile,
            KeyError,
            TypeError,
            ValueError,
            RuntimeError,
            AttributeError,
        ) as exc:
            if isinstance(exc, ValidationError):
                raise
            raise ValidationError("نسخه پشتیبان نامعتبر یا آسیب‌دیده است.") from exc
        recovery = db.path.parent / "backups" / f"before-restore-{uuid4().hex}.zip"
        full_backup(db, recovery)
        for name in needed:
            install_file(db, paths[name], name[12:])
        db.restore(snap)
        return recovery, int(manifest["missing_legacy"])
