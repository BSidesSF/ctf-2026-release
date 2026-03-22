FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV CALIBRATE=0
ENV HTTP_PORT=8080
ENV HTTPS_PORT=8443
ENV PUBLIC_HTTPS_PORT=8443

RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    openssl \
 && rm -rf /var/lib/apt/lists/*

RUN useradd -u 2000 -m -d /home/ctf -s /bin/bash -U ctf

WORKDIR /app

COPY app /app
COPY certs /certs

RUN chown -R root:ctf /app /certs /home/ctf \
 && chmod -R ugo+rX /app /certs \
 && chmod 640 /certs/challenge-ca.key /certs/challenge.key

EXPOSE 8080 8443

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=5 \
  CMD curl -fsS http://127.0.0.1:8080/ >/dev/null || exit 1

USER 2000

CMD ["python", "server.py"]
