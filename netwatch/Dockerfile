# netwatch (2026-10-15): system health, crash reports and the Wi-Fi monitor.
# Standard library only; no extra packages.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY netwatch.py ap_readers.py sensors.py ./
CMD ["python", "netwatch.py"]
