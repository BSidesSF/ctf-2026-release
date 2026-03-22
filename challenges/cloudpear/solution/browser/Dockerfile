FROM debian:bullseye-slim

ENV DEBIAN_FRONTEND=noninteractive
ENV DISPLAY=:99
ENV SCREEN_GEOMETRY=1280x800x24
ENV FIREFOX_VERSION=4.0
ENV FIREFOX_LOCALE=en-US
ENV FIREFOX_URL=http://challenge:8080/

RUN apt-get update && apt-get install -y --no-install-recommends \
    bzip2 \
    ca-certificates \
    curl \
    fluxbox \
    fonts-dejavu-core \
    libasound2 \
    libdbus-glib-1-2 \
    libglib2.0-0 \
    libgtk2.0-0 \
    libice6 \
    libnss3-tools \
    libsm6 \
    libx11-xcb1 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrender1 \
    libxt6 \
    libxtst6 \
    novnc \
    procps \
    python3 \
    websockify \
    x11-utils \
    x11vnc \
    xdotool \
    xvfb \
 && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /opt/firefox4 /opt/firefox-profile /opt/certs \
 && curl -fsSL "https://archive.mozilla.org/pub/firefox/releases/${FIREFOX_VERSION}/linux-x86_64/${FIREFOX_LOCALE}/firefox-${FIREFOX_VERSION}.tar.bz2" \
    -o /tmp/firefox.tar.bz2 \
 && tar -xjf /tmp/firefox.tar.bz2 -C /opt/firefox4 --strip-components=1 \
 && rm /tmp/firefox.tar.bz2 \
 && /opt/firefox4/firefox --version

COPY solution/browser/start-firefox4.sh /usr/local/bin/start-firefox4.sh
COPY solution/browser/firefox-profile/user.js /opt/firefox-profile/user.js
COPY challenge/certs/challenge-ca.crt /opt/certs/challenge-ca.crt

RUN certutil -N -d dbm:/opt/firefox-profile --empty-password \
 && certutil -A -d dbm:/opt/firefox-profile -n "Challenge CA" -t "CT,C,C" -i /opt/certs/challenge-ca.crt \
 && chmod +x /usr/local/bin/start-firefox4.sh

EXPOSE 5900 6080

HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 \
  CMD curl -fsS http://127.0.0.1:6080/vnc.html >/dev/null || exit 1

ENTRYPOINT ["/usr/local/bin/start-firefox4.sh"]
