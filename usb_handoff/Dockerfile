# USB hand-off helper (2026-10-17): writes waiting messages to approved USB sticks.
# Standard library only, no network.
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY handoff_helper.py stick_files.py install_stick.py ./
COPY tests ./tests
CMD ["python", "handoff_helper.py"]
