FROM golang:1.26-alpine AS builder
WORKDIR /src

COPY go.mod go.sum ./
RUN go mod download

COPY . .
RUN CGO_ENABLED=0 GOOS=linux GOARCH=amd64 go build -o /out/server ./cmd/server

FROM alpine:3.20 AS db-snapshot
WORKDIR /seed

RUN apk add --no-cache sqlite

COPY cmd/server/instance/ /seed/
RUN test -s /seed/see-two.db \
  && sqlite3 /seed/see-two.db "PRAGMA wal_checkpoint(TRUNCATE);" \
  && rm -f /seed/*.log /seed/*.txt /seed/*.db-wal /seed/*.db-shm

FROM alpine:3.20
WORKDIR /app
COPY --from=builder /out/server /app/server
COPY --from=db-snapshot /seed/see-two.db /data/db/see-two.db
COPY certs/ca-cert.pem /app/certs/ca-cert.pem
COPY certs/server-cert.pem /app/certs/server-cert.pem
COPY certs/server-key.pem /app/certs/server-key.pem

RUN addgroup -S -g 1000 ctf \
  && adduser -S -D -H -u 1000 -G ctf ctf \
  && mkdir -p /data/db \
  && chown -R 1000:1000 /app /data \
  && chmod 0644 /app/certs/ca-cert.pem /app/certs/server-cert.pem \
  && chmod 0600 /app/certs/server-key.pem

USER 1000

EXPOSE 8443
ENTRYPOINT ["/app/server"]
CMD ["-addr", "0.0.0.0:8443", "-cert-dir", "/app/certs", "-db", "/data/db/see-two.db"]
