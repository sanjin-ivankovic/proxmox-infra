# syntax=docker/dockerfile:1@sha256:572cebbc2b15e6f84c077742952674889cb63cd5e9b80abdffcbe587b6f19183
# Dockerfile for dnscrypt-proxy — encrypted DNS proxy with Anonymized DNS support

# Build arguments for version control and base image selection
ARG DEBIAN_VERSION=trixie-slim@sha256:62bd423aeee912639ca8ee681c2b762cb3e25137e0a92b20be455898a9f034ad
ARG DNSCRYPT_PROXY_VERSION=2.1.22

################################################################################
# Stage 1: Download and verify pre-built binary
################################################################################
FROM debian:${DEBIAN_VERSION} AS download

ARG DNSCRYPT_PROXY_VERSION

ENV DNSCRYPT_PROXY_VERSION=${DNSCRYPT_PROXY_VERSION} \
  DNSCRYPT_PROXY_SHA256=240242ade9fcaf4370f4fc4f8da4596bbd7ce07f88e586722aa01d2c627c6e96 \
  DNSCRYPT_PROXY_URL=https://github.com/DNSCrypt/dnscrypt-proxy/releases/download

WORKDIR /tmp/src

# The project's public key for .minisig files. Its newer key signs .minisig2,
# which needs minisign 2.0; Debian trixie has 0.12.
COPY data/dnscrypt-proxy.pub /tmp/src/

RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
  --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
  set -e -x && \
  DEBIAN_FRONTEND=noninteractive apt-get update && \
  apt-get install -y --no-install-recommends ca-certificates curl minisign && \
  curl -sSL --retry 3 --retry-delay 5 \
  "${DNSCRYPT_PROXY_URL}/${DNSCRYPT_PROXY_VERSION}/dnscrypt-proxy-linux_x86_64-${DNSCRYPT_PROXY_VERSION}.tar.gz" \
  -o dnscrypt-proxy.tar.gz && \
  echo "${DNSCRYPT_PROXY_SHA256}  dnscrypt-proxy.tar.gz" | sha256sum -c - && \
  curl -fsSL --retry 3 --retry-delay 5 \
  "${DNSCRYPT_PROXY_URL}/${DNSCRYPT_PROXY_VERSION}/dnscrypt-proxy-linux_x86_64-${DNSCRYPT_PROXY_VERSION}.tar.gz.minisig" \
  -o dnscrypt-proxy.tar.gz.minisig && \
  minisign -Vm dnscrypt-proxy.tar.gz -p dnscrypt-proxy.pub && \
  tar xzf dnscrypt-proxy.tar.gz && \
  mv linux-x86_64/dnscrypt-proxy /usr/local/bin/dnscrypt-proxy && \
  chmod 755 /usr/local/bin/dnscrypt-proxy

################################################################################
# Stage 2: Final runtime image
################################################################################
FROM debian:${DEBIAN_VERSION}

ARG DNSCRYPT_PROXY_VERSION

# Copy binary from download stage
COPY --from=download /usr/local/bin/dnscrypt-proxy /usr/local/bin/dnscrypt-proxy

# Copy entrypoint script
COPY --chmod=755 data/entrypoint.sh /entrypoint.sh

# Install runtime dependencies and create non-root user
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
  --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
  set -x && \
  DEBIAN_FRONTEND=noninteractive apt-get update && \
  apt-get install -y --no-install-recommends ca-certificates && \
  groupadd -r dnscrypt && \
  useradd -r -g dnscrypt -s /bin/false -d /var/cache/dnscrypt-proxy dnscrypt && \
  mkdir -p /var/cache/dnscrypt-proxy && \
  chown -R dnscrypt:dnscrypt /var/cache/dnscrypt-proxy && \
  rm -rf /tmp/* /var/tmp/*

# Copy configuration after user creation so ownership can be set correctly
COPY --chmod=644 --chown=dnscrypt:dnscrypt data/dnscrypt-proxy.toml /var/cache/dnscrypt-proxy/dnscrypt-proxy.toml

WORKDIR /var/cache/dnscrypt-proxy

# Run as non-root user (port 5354 is unprivileged)
USER dnscrypt

# Expose DNS port (5354 for co-located Unbound setup) and monitoring UI
EXPOSE 5354/tcp
EXPOSE 5354/udp
EXPOSE 8080/tcp

# Health check using dnscrypt-proxy's built-in resolve command
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
  CMD dnscrypt-proxy -resolve example.com -config /var/cache/dnscrypt-proxy/dnscrypt-proxy.toml | grep -q "." || exit 1

# Consolidated labels following OCI image spec
LABEL maintainer="Maintainer Name" \
  org.opencontainers.image.version="${DNSCRYPT_PROXY_VERSION}" \
  org.opencontainers.image.title="example/dnscrypt-proxy" \
  org.opencontainers.image.description="Encrypted DNS proxy with Anonymized DNS support" \
  org.opencontainers.image.url="https://github.com/DNSCrypt/dnscrypt-proxy" \
  org.opencontainers.image.vendor="Maintainer Name" \
  org.opencontainers.image.licenses="ISC" \
  org.opencontainers.image.source="https://source.example.com/example-org/proxmox-infra"

CMD ["/entrypoint.sh"]
