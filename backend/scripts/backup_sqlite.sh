#!/usr/bin/env bash
# Consistent hot-backup script for WKBN SQLite database and uploaded media.
# Uses Python sqlite3.Connection.backup() so concurrent readers/writers stay consistent.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-$BACKEND_DIR/.venv/bin/python}"
if [ ! -x "$PYTHON_BIN" ]; then
  PYTHON_BIN="python3"
fi

DB_PATH="${SQLITE_DB_PATH:-$BACKEND_DIR/db.sqlite3}"
MEDIA_DIR="${DJANGO_MEDIA_ROOT:-$BACKEND_DIR/media}"
BACKUP_ROOT="${1:-$BACKEND_DIR/backups}"
TIMESTAMP="$(date +"%Y%m%d_%H%M%S")"
TARGET_DIR="$BACKUP_ROOT/wkbn_backup_$TIMESTAMP"

if [ ! -f "$DB_PATH" ]; then
  echo "Error: SQLite database not found at $DB_PATH" >&2
  exit 1
fi

if [ -e "$TARGET_DIR" ]; then
  echo "Error: Backup directory $TARGET_DIR already exists. Refusing to overwrite." >&2
  exit 1
fi

mkdir -p "$TARGET_DIR"
DB_DEST="$TARGET_DIR/db.sqlite3"
MEDIA_ARCHIVE="$TARGET_DIR/media.tar.gz"

echo "Creating consistent SQLite backup at $DB_DEST..."
"$PYTHON_BIN" -c '
import sqlite3, sys
src_path, dst_path = sys.argv[1], sys.argv[2]
src = sqlite3.connect(src_path, timeout=20.0)
dst = sqlite3.connect(dst_path)
try:
    with dst:
        src.backup(dst)
    check = dst.execute("PRAGMA integrity_check;").fetchone()
    if not check or check[0] != "ok":
        raise RuntimeError(f"Integrity check failed: {check}")
finally:
    dst.close()
    src.close()
print("SQLite backup integrity_check: ok")
' "$DB_PATH" "$DB_DEST"

if [ -d "$MEDIA_DIR" ]; then
  echo "Archiving uploaded media separately at $MEDIA_ARCHIVE..."
  tar -czf "$MEDIA_ARCHIVE" -C "$(dirname "$MEDIA_DIR")" "$(basename "$MEDIA_DIR")"
else
  echo "No media directory found at $MEDIA_DIR; skipping media archive."
fi

echo "Backup completed cleanly in: $TARGET_DIR"
