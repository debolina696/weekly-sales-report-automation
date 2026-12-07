"""
Step 1 - Ingest.

Takes the newest upload from data/inbox (a .zip, a folder of CSVs, or a single
CSV), checks that every required file is present, saves an untouched copy in
data/archive with a date + name stamp, and hands the files to the cleaner.
"""
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import config


@dataclass
class IngestResult:
    files: dict            # required file name -> path of the extracted copy
    archive_path: Path     # where the untouched raw upload was archived
    upload_path: Path      # the original item in the inbox
    staging_dir: Path      # temporary working folder (deleted by main.py)


def _visible_items(folder: Path):
    return [p for p in folder.iterdir() if not p.name.startswith(".")]


def _find_required(folder: Path) -> dict:
    """Locate the required CSVs anywhere inside folder (case-insensitive)."""
    found = {}
    for path in folder.rglob("*.csv"):
        if "__MACOSX" in path.parts:
            continue
        found[path.name.lower()] = path
    missing = [name for name in config.REQUIRED_FILES if name.lower() not in found]
    if missing:
        raise FileNotFoundError(
            "Upload is missing required file(s): " + ", ".join(missing)
        )
    return {name: found[name.lower()] for name in config.REQUIRED_FILES}


def ingest() -> IngestResult:
    config.INBOX_DIR.mkdir(parents=True, exist_ok=True)
    config.ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)

    items = _visible_items(config.INBOX_DIR)
    if not items:
        raise FileNotFoundError(
            f"Inbox is empty. Drop a .zip or a folder of CSVs into: {config.INBOX_DIR}"
        )
    items.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    upload = items[0]
    if len(items) > 1:
        print(f"  Note: {len(items)} items in inbox - processing the newest: {upload.name}")

    staging = Path(tempfile.mkdtemp(prefix="sales_ingest_"))
    try:
        # 1. Unpack into a temporary staging folder
        if upload.is_file() and upload.suffix.lower() == ".zip":
            with zipfile.ZipFile(upload) as zf:
                zf.extractall(staging)
        elif upload.is_dir():
            shutil.copytree(upload, staging / upload.name)
        elif upload.suffix.lower() == ".csv":
            shutil.copy2(upload, staging / upload.name)
        else:
            raise ValueError(f"Unsupported upload type: {upload.name} (use .zip, folder or .csv)")

        # 2. Validate
        files = _find_required(staging)

        # 3. Archive an untouched copy with date + name
        stamp = datetime.now().strftime("%Y-%m-%d_%H%M")
        base_name = upload.stem if upload.is_file() else upload.name
        safe_name = "".join(c if c.isalnum() or c in "-_" else "_" for c in base_name)
        archive_path = config.ARCHIVE_DIR / f"{stamp}_{safe_name}.zip"
        if upload.is_file() and upload.suffix.lower() == ".zip":
            shutil.copy2(upload, archive_path)
        else:
            shutil.make_archive(str(archive_path.with_suffix("")), "zip", root_dir=staging)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise

    print(f"  Archived raw upload -> {archive_path.name}")
    return IngestResult(files=files, archive_path=archive_path,
                        upload_path=upload, staging_dir=staging)


def clear_inbox(result: IngestResult) -> None:
    """Remove the processed upload from the inbox (call only after success)."""
    if result.upload_path.is_dir():
        shutil.rmtree(result.upload_path, ignore_errors=True)
    else:
        result.upload_path.unlink(missing_ok=True)
