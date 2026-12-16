#!/usr/bin/env bash
# Safe SQLite + media restore helper for WKBN.
# Refuses to overwrite an existing database unless --confirm is passed explicitly.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-$BACKEND_DIR/.venv/bin/python}"
if [ ! -x "$PYTHON_BIN" ]; then
  PYTHON_BIN="python3"
fi

if [ $# -lt 1 ]; then
  echo "Usage: $0 <backup_dir> [--confirm]" >&2
  exit 1
fi

BACKUP_DIR="$1"
CONFIRM="${2:-}"
DB_SRC="$BACKUP_DIR/db.sqlite3"
MEDIA_ARCHIVE="$BACKUP_DIR/media.tar.gz"
DB_DEST="${SQLITE_DB_PATH:-$BACKEND_DIR/db.sqlite3}"
MEDIA_PARENT="$(dirname "${DJANGO_MEDIA_ROOT:-$BACKEND_DIR/media}")"

if [ ! -f "$DB_SRC" ]; then
  echo "Error: Backup database not found at $DB_SRC" >&2
  exit 1
fi

"$PYTHON_BIN" -c '
import sqlite3, sys
conn = sqlite3.connect(sys.argv[1])
try:
    res = conn.execute("PRAGMA integrity_check;").fetchone()
    if not res or res[0] != "ok":
        raise RuntimeError(f"Backup corrupted: {res}")
finally:
    conn.close()
print("Verified backup SQLite integrity_check: ok")
' "$DB_SRC"

if [ -e "$DB_DEST" ] && [ "$CONFIRM" != "--confirm" ]; then
  echo "Refusing to overwrite existing database at $DB_DEST." >&2
  echo "Stop running Django/worker processes and re-run with --confirm:" >&2
  echo "  $0 \"$BACKUP_DIR\" --confirm" >&2
  exit 1
fi

if [ -e "$DB_DEST" ]; then
  SAFETY_COPY="$DB_DEST.pre_restore_$(date +"%Y%m%d_%H%M%S")"
  cp "$DB_DEST" "$SAFETY_COPY"
  echo "Saved safety copy of prior DB at $SAFETY_COPY"
fi

cp "$DB_SRC" "$DB_DEST"
echo "Restored SQLite database to $DB_DEST"

if [ -f "$MEDIA_ARCHIVE" ]; then
  tar -xzf "$MEDIA_ARCHIVE" -C "$MEDIA_PARENT"
  echo "Restored uploaded media into $MEDIA_PARENT"
fi
