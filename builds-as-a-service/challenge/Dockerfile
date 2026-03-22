FROM moby/buildkit:v0.17.1-rootless

USER root

RUN apk add --no-cache hashcash openssl python3 socat

COPY --chmod=755 entrypoint.sh /usr/local/bin/entrypoint.sh
COPY --chmod=755 pow.sh /usr/local/bin/pow.sh
COPY --chmod=755 src/server.py /usr/local/bin/server.py
COPY --chmod=644 Dockerfile.flag.template /tmp/Dockerfile.flag.template
COPY --chmod=644 flag.txt /flag.txt
COPY --chown=1000:1000 buildkitd.toml /home/user/.config/buildkit/buildkitd.toml

USER 1000

EXPOSE 4445

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
