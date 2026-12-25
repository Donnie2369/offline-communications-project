# Video for the Shelter Feed (2026-10-17): converts uploaded videos, makes
# captions with whisper.cpp, and plays live cameras as HLS.  See media_service.py.
# whisper.cpp is built here, on the server, for this server's processor
# (needs internet once, at build time).  The captions model is downloaded
# later from the Manager, also once.
# 2026-10-30: on arm64 (the Raspberry Pi set is built on the QTH under emulation) GGML_NATIVE is off, so the
# program does not use processor features of the build machine that a Pi 5 lacks.
FROM python:3.12-slim AS whisper
RUN apt-get update && apt-get install -y --no-install-recommends git cmake build-essential ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN git clone --depth 1 --branch v1.9.5 https://github.com/ggml-org/whisper.cpp /src \
    && NATIVE=ON && if [ "$(dpkg --print-architecture)" = arm64 ]; then NATIVE=OFF; fi \
    && cmake -S /src -B /build -DBUILD_SHARED_LIBS=OFF -DWHISPER_BUILD_TESTS=OFF -DWHISPER_BUILD_EXAMPLES=ON -DGGML_NATIVE=$NATIVE \
    && cmake --build /build -j --config Release --target whisper-cli

FROM python:3.12-slim
# 2026-10-22: Intel's VA-API driver for hardware H.264 encoding of lives (Intel graphics only; the service
# tests it at start and falls back to software).  The full driver is in Debian's non-free section.
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libgomp1 ca-certificates \
    && if [ "$(dpkg --print-architecture)" = amd64 ]; then \
         sed -i 's/^Components: main$/Components: main non-free non-free-firmware/' /etc/apt/sources.list.d/debian.sources \
         && apt-get update && apt-get install -y --no-install-recommends intel-media-va-driver-non-free \
         || echo "Intel VA-API driver not installed: lives use software encoding"; fi \
    && rm -rf /var/lib/apt/lists/*
COPY --from=whisper /build/bin/whisper-cli /usr/local/bin/whisper-cli
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN pip install --no-cache-dir piper-tts==1.8.0
COPY media_service.py translate_service.py ./
COPY tests ./tests
CMD ["python", "media_service.py"]
