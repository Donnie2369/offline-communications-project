# Backup helper (2026-10-15): makes the system backup when the Manager asks.
# Standard library only.  Reads the server through read-only mounts.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backup_helper.py data_copy.py drive_set.py RESTORE.txt restore.sh ./
CMD ["python", "backup_helper.py"]
