FROM debian:trixie-slim

RUN apt-get update && apt-get install -y \
    curl \
    tar \
    bzip2 \
    binutils-multiarch \
    && rm -rf /var/lib/apt/lists/*

# Install latest Go release (architecture-independent)
RUN ARCH=$(dpkg --print-architecture) && \
    case "$ARCH" in \
        amd64) GOARCH=amd64 ;; \
        arm64) GOARCH=arm64 ;; \
        armhf) GOARCH=armv6l ;; \
        i386) GOARCH=386 ;; \
        *) echo "Unsupported architecture: $ARCH" && exit 1 ;; \
    esac && \
    LATEST_GO=$(curl -s https://go.dev/VERSION?m=text | head -n 1) && \
    curl -L "https://go.dev/dl/${LATEST_GO}.linux-${GOARCH}.tar.gz" -o go.tar.gz && \
    tar -C /usr/local -xzf go.tar.gz && \
    rm go.tar.gz

# Add Go to PATH for ctf user
ENV PATH="/usr/local/go/bin:${PATH}"

# Create ctf user with home directory
RUN useradd -u 2000 -m -d /home/ctf -s /bin/bash -U ctf

WORKDIR /home/ctf

COPY flag.txt .

RUN mkdir -p src keys static

COPY --chown=ctf:ctf go.mod go.sum selfsigned.go spec.txt src/
COPY --chown=ctf:ctf cmd src/cmd
COPY --chown=ctf:ctf internal src/internal
COPY --chown=ctf:ctf keys/ keys/

RUN cp -r src src_release && \
    rm -rf src_release/internal/testdata && \
    find src_release -name '_test.go' -delete && \
    find src_release -type f ! -name '*.go' ! -name '*.mod' -delete && \
    tar cjf src_release.tar.bz2 -C src_release . && \
    rm -rf src_release

RUN cd src &&  ls -alR && \
    CGO_ENABLED=0 go build -o ../webui ./cmd/webui && \
    CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -o selfsigned-linux-amd64 ./cmd/selfsigned && \
    CGO_ENABLED=0 GOOS=linux GOARCH=arm64 go build -o selfsigned-linux-arm64 ./cmd/selfsigned && \
    echo "Signing selfsigned-linux-amd64" && \
    go run ./cmd/selfsigned sign -k ../keys/server selfsigned-linux-amd64 ../static/selfsigned-amd64 && \
    echo "Signing selfsigned-linux-arm64" && \
    go run ./cmd/selfsigned sign -k ../keys/server selfsigned-linux-arm64 ../static/selfsigned-arm64

RUN rm -rf src keys/server

RUN chown -R root:ctf /home/ctf && chmod -R ugo-w,ug+rX /home/ctf

# Switch to ctf user
USER 2000

EXPOSE 8080

CMD ["./webui", "-pubkey", "keys/server.pub"]
