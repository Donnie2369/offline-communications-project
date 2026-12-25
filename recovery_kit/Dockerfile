# Recovery Kit helper (2026-10-15).  Its own small image: Python plus the
# tools for package mirrors (debmirror) and checking signatures (gnupg), and
# the Debian and Ubuntu archive keys debmirror checks the mirrors against.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        debmirror gnupg gpgv ca-certificates debian-archive-keyring ubuntu-keyring xz-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY recovery_helper.py manifest.json release_verify.py release-keys.pub ./

CMD ["python", "recovery_helper.py"]
