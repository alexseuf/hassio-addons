ARG BUILD_FROM=ghcr.io/home-assistant/amd64-base:latest
FROM --platform=$BUILDPLATFORM golang:1.25-alpine AS builder
ARG BUILD_FROM
RUN apk add --no-cache git
WORKDIR /src
RUN git clone https://github.com/alexseuf/nexa-mqtt.git . && git checkout c1d7c6c58d42d601478b5f2642e2e27fa554df61
RUN go test ./...
RUN case "$BUILD_FROM" in *"aarch64-base"*) export GOARCH=arm64;; *"armhf-base"*) export GOARCH=arm GOARM=6;; *"armv7-base"*) export GOARCH=arm GOARM=7;; *"amd64-base"*) export GOARCH=amd64;; *) exit 1;; esac && CGO_ENABLED=0 GOOS=linux go build -o /out/nexa-mqtt ./cmd/nexa-mqtt
FROM $BUILD_FROM
COPY config.json /
RUN apk --no-cache add jq python3 py3-websockets
COPY --from=builder /out/nexa-mqtt /nexa-mqtt
COPY rootfs/docker-entrypoint.sh /
COPY rootfs/dashboard-installer.py /
COPY --from=builder /src/dashboard/dashboard.json /dashboard.json
RUN chmod a+x /nexa-mqtt /docker-entrypoint.sh
ENTRYPOINT ["/docker-entrypoint.sh"]
