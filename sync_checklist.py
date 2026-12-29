"""Auto-updater and backup sync helper for UniMed_Checklist.txt and D:\\Lab AR\\UniMed."""

from __future__ import annotations

import argparse
import re
import shutil
from datetime import datetime
from pathlib import Path

SOURCE_DIR = Path(__file__).resolve().parent
BACKUP_DIR = Path(r"D:\Lab AR\UniMed")
CHECKLIST_NAME = "UniMed_Checklist.txt"
SKIP_NAMES = {"__pycache__"}


def now_stamp() -> str:
    """Return local date and timestamp strings."""
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def today_date() -> str:
    """Return YYYY-MM-DD for checklist items."""
    return datetime.now().strftime("%Y-%m-%d")


def update_last_updated(text: str) -> str:
    """Refresh the Last Updated header line in UniMed_Checklist.txt."""
    return re.sub(
        r"^Last Updated:.*$",
        f"Last Updated:      {now_stamp()} (+06:00)",
        text,
        flags=re.MULTILINE,
    )


def insert_checklist_item(text: str, marker: str, item_line: str) -> str:
    """Insert a checklist line under COMPLETED TASKS or PENDING / FUTURE TASKS."""
    if item_line in text:
        return text
    if marker == "[x]":
        anchor = "------------------------------------------------------------------------\nPENDING / FUTURE TASKS ([ ])"
        replacement = f"{item_line}\n\n{anchor}"
        if anchor in text:
            return text.replace(anchor, replacement, 1)
    else:
        anchor = "------------------------------------------------------------------------\nHOW AUTO-UPDATE WORKS"
        replacement = f"{item_line}\n\n{anchor}"
        if anchor in text:
            return text.replace(anchor, replacement, 1)
    return text.rstrip() + f"\n{item_line}\n"


def mark_pending_done(text: str, query: str) -> tuple[str, bool]:
    """Convert a matching [ ] pending task into [x] completed."""
    lines = text.splitlines()
    matched_text = None
    kept: list[str] = []
    for line in lines:
        if line.startswith("[ ] ") and query.lower() in line.lower() and matched_text is None:
            matched_text = line[4:].strip()
            continue
        kept.append(line)
    if not matched_text:
        return text, False
    updated = "\n".join(kept) + "\n"
    updated = insert_checklist_item(updated, "[x]", f"[x] ({today_date()}) {matched_text}")
    return updated, True


def sync_to_backup() -> list[str]:
    """Copy all UniMed files in original format to D:\\Lab AR\\UniMed."""
    copied: list[str] = []
    if not BACKUP_DIR.parent.exists():
        BACKUP_DIR.parent.mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    for src in SOURCE_DIR.rglob("*"):
        if any(part in SKIP_NAMES for part in src.parts):
            continue
        rel = src.relative_to(SOURCE_DIR)
        dst = BACKUP_DIR / rel
        if src.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            copied.append(str(rel))

    checklist_src = SOURCE_DIR / CHECKLIST_NAME
    if checklist_src.is_file():
        shutil.copy2(checklist_src, BACKUP_DIR.parent / CHECKLIST_NAME)
        copied.append(str(BACKUP_DIR.parent / CHECKLIST_NAME))
    return copied


def main() -> None:
    parser = argparse.ArgumentParser(description="Update UniMed_Checklist.txt and sync to D:\\Lab AR\\UniMed.")
    parser.add_argument("--done", action="append", default=[], help="Add a completed [x] task (or complete a matching [ ] task).")
    parser.add_argument("--todo", action="append", default=[], help="Add a pending [ ] task.")
    parser.add_argument("--sync", action="store_true", help="Sync project files and checklist to D:\\Lab AR\\UniMed.")
    args = parser.parse_args()

    checklist_path = SOURCE_DIR / CHECKLIST_NAME
    text = checklist_path.read_text(encoding="utf-8")

    for done_item in args.done:
        updated, converted = mark_pending_done(text, done_item)
        if not converted:
            updated = insert_checklist_item(updated, "[x]", f"[x] ({today_date()}) {done_item.strip()}")
        text = updated

    for todo_item in args.todo:
        text = insert_checklist_item(text, "[ ]", f"[ ] {todo_item.strip()}")

    text = update_last_updated(text)
    checklist_path.write_text(text, encoding="utf-8")

    if args.sync or args.done or args.todo:
        copied = sync_to_backup()
        print(f"Synced {len(copied)} files to {BACKUP_DIR}")
    else:
        print(f"Updated {checklist_path}")


if __name__ == "__main__":
    main()
