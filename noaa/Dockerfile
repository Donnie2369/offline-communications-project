# NOAA Weather Radio stream (2026-10-17).  rtl-sdr tunes the USB radio dongle,
# ffmpeg turns the sound (or an internet stream) into one small MP3 stream.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends rtl-sdr ffmpeg \
    && rm -rf /var/lib/apt/lists/*
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY noaa_stream.py ./
EXPOSE 8090
CMD ["python", "noaa_stream.py"]
