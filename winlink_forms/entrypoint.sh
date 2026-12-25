#!/bin/bash
set -e

# Create necessary directories if they don't exist
mkdir -p forms submissions

# Set proper permissions
# (2026-10-19) except the system backups, which hold every key: they stay readable by root only.
find forms submissions -path submissions/manager/backup/files -prune -o -exec chmod 777 {} + 2>/dev/null || true
if [ -d submissions/manager/backup/files ]; then
  chmod 700 submissions/manager/backup/files
  find submissions/manager/backup/files -type f -exec chmod 600 {} + 2>/dev/null || true
fi

# Execute the command passed to the container
exec "$@"
