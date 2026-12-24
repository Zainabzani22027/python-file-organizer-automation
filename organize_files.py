#!/usr/bin/env python3
"""
Safe and repeatable File Organizer Automation.

Features:
- Copies files without deleting originals.
- Organizes files by extension.
- Cleans filenames.
- Handles filename clashes using -1, -2, etc.
- Supports dry-run without changing files or logs.
- Skips identical files on repeated runs.
- Logs every file and its status.
- Handles individual file errors safely.
"""

from pathlib import Path
import argparse
import hashlib
import re
import shutil
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parent
SOURCE_DIR = BASE_DIR / "sample_files"
OUTPUT_DIR = BASE_DIR / "organized"
LOG_FILE = BASE_DIR / "automation_log.txt"

CATEGORY_EXTENSIONS = {
    "Documents": {
        ".pdf", ".doc", ".docx", ".txt", ".rtf", ".md"
    },
    "Images": {
        ".png", ".jpg", ".jpeg", ".gif",
        ".bmp", ".svg", ".webp"
    },
    "Data": {
        ".csv", ".xlsx", ".xls", ".json", ".xml", ".sql"
    }
}


def category_for(path):
    """Identify the correct folder based on file extension."""
    extension = path.suffix.lower()

    for category, extensions in CATEGORY_EXTENSIONS.items():
        if extension in extensions:
            return category

    return "Other"


def clean_name(filename):
    """Convert filenames into clean lowercase names."""
    path = Path(filename)

    stem = path.stem.lower()

    # Remove duplicate markers such as (2), (3), etc.
    stem = re.sub(r"\s*\(\s*\d+\s*\)", "", stem)

    # Remove the word Copy.
    stem = re.sub(r"\bcopy\b", "", stem, flags=re.IGNORECASE)

    # Replace spaces, underscores and hyphens consistently.
    stem = re.sub(r"[\s_-]+", "-", stem)

    # Remove unwanted characters.
    stem = re.sub(r"[^a-z0-9.-]", "", stem)

    stem = re.sub(r"-+", "-", stem).strip("-._")

    if not stem:
        stem = "file"

    return f"{stem}{path.suffix.lower()}"


def sha256(path):
    """Calculate a file's SHA-256 hash."""
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(65536), b""):
            digest.update(chunk)

    return digest.hexdigest()


def collect_files():
    """Collect source files without scanning the output folder."""
    if not SOURCE_DIR.exists():
        raise FileNotFoundError(
            f"Source folder not found: {SOURCE_DIR}"
        )

    if not SOURCE_DIR.is_dir():
        raise NotADirectoryError(SOURCE_DIR)

    return sorted(
        path for path in SOURCE_DIR.rglob("*")
        if path.is_file()
    )


def choose_destination(source, folder, planned):
    """
    Find a safe destination.

    Returns:
        destination path
        whether an identical file already exists
    """
    clean = clean_name(source.name)

    stem = Path(clean).stem
    suffix = Path(clean).suffix

    source_hash = sha256(source)

    number = 0

    while True:
        if number == 0:
            candidate = folder / clean
        else:
            candidate = folder / f"{stem}-{number}{suffix}"

        # Check destinations already planned in this run.
        if candidate in planned:
            if planned[candidate] == source_hash:
                return candidate, True

            number += 1
            continue

        # Check destinations already present on disk.
        if candidate.exists():
            if candidate.is_file():
                if sha256(candidate) == source_hash:
                    return candidate, True

            number += 1
            continue

        planned[candidate] = source_hash
        return candidate, False


def save_log(lines):
    """Append the current run's records to the log file."""
    with LOG_FILE.open("a", encoding="utf-8") as log:
        log.write("\n".join(lines) + "\n")


def main():
    parser = argparse.ArgumentParser(
        description="Safe File Organizer Automation"
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview the plan without copying files or changing logs."
    )

    args = parser.parse_args()

    try:
        files = collect_files()
    except (OSError, PermissionError) as error:
        print(f"ERROR: {error}")
        return

    if not files:
        print("No files found in sample_files.")
        return

    print(f"Found {len(files)} file(s).")

    if args.dry_run:
        print("\nDRY RUN: Preview only. No files or logs will be changed.\n")

    else:
        answer = input(
            "\nThis will COPY files. Originals will remain untouched."
            "\nContinue? (yes/no): "
        )

        if answer.strip().lower() not in {"yes", "y"}:
            print("Cancelled. No files were copied.")
            return

    planned = {}

    run_lines = [
        f"\nRun started: {datetime.now().isoformat(timespec='seconds')}",
        f"Mode: {'DRY RUN' if args.dry_run else 'COPY'}"
    ]

    copied = 0
    skipped = 0
    failed = 0

    for original in files:

        category = category_for(original)
        target_folder = OUTPUT_DIR / category

        try:
            target, already_exists = choose_destination(
                original, target_folder, planned
            )

            if already_exists:
                status = (
                    "WOULD SKIP (identical file exists)"
                    if args.dry_run
                    else "SKIPPED (identical file exists)"
                )
                skipped += 1

            elif args.dry_run:
                status = "WOULD COPY"

            else:
                target_folder.mkdir(parents=True, exist_ok=True)

                shutil.copy2(original, target)

                status = "COPIED"
                copied += 1

            message = (
                f"{original.name} -> {target} [{status}]"
            )

        except (OSError, PermissionError) as error:
            status = f"ERROR: {error}"
            message = f"{original.name} [{status}]"
            failed += 1

        print(message)
        run_lines.append(message)

    run_lines.extend([
        "",
        f"Total files: {len(files)}",
        f"Copied: {copied}",
        f"Skipped: {skipped}",
        f"Failed: {failed}",
        "Original files were never deleted or moved.",
        "Run finished."
    ])

    print("\n---------- SUMMARY ----------")
    print(f"Total files: {len(files)}")
    print(f"Copied: {copied}")
    print(f"Skipped: {skipped}")
    print(f"Failed: {failed}")

    if args.dry_run:
        print("\nDry run completed. No log was changed.")
        print("Run without --dry-run to perform the copy.")

    else:
        try:
            save_log(run_lines)
            print(f"\nLog saved to: {LOG_FILE}")
        except OSError as error:
            print(f"\nCould not save log: {error}")


if __name__ == "__main__":
    main()
