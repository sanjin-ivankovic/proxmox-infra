#!/usr/bin/env bash
# Verify the cosign signature of every self-built image the compose stacks
# deploy (${REGISTRY_IMAGE}/<name>:<tag> in services/*/docker-compose.yml)
# against the Vault Transit key, before CI asks Komodo to deploy. Exit 1 if any
# image has no signature from that key.
#
# It checks what each tag points to now. Komodo pulls the tag a few seconds
# later, so a push in between is not covered.
#
# The images are signed without a transparency log, so --rekor-threshold=0.
# The prefix comes from komodo/variables.toml, the value Komodo substitutes.
#
# Usage: scripts/verify_signatures.sh [--list] [repo-root]
#   --list      print the image refs, verify nothing (scan:deployed-images)
#   COSIGN_PUB  public key (default /opt/ci/config/cosign.pub, baked in ci-base)

set -euo pipefail

list=0
if [ "${1:-}" = "--list" ]; then
    list=1
    shift
fi
cd "${1:-.}"
key="${COSIGN_PUB:-/opt/ci/config/cosign.pub}"

prefix=$(python3 -c '
import tomllib
variables = tomllib.load(open("komodo/variables.toml", "rb"))["variable"]
print(next(v["value"] for v in variables if v["name"] == "REGISTRY_IMAGE"))
')

# Every image: value that names the variable or this registry is self-built and
# must have the one form verified below; any other form would go unchecked.
refs=$(sed -nE "s/^[[:space:]]*image:[[:space:]]*[\"']?([^\"'[:space:]]+).*/\1/p" services/*/docker-compose.yml \
    | { grep -F -e 'REGISTRY_IMAGE' -e "${prefix%%/*}/" || true; } | sort -u)
if [ -z "$refs" ]; then
    echo "no \${REGISTRY_IMAGE} images in services/*/docker-compose.yml" >&2
    exit 1
fi

failed=0
for ref in $refs; do
    if ! [[ "$ref" =~ ^\$\{REGISTRY_IMAGE\}/[a-z0-9._-]+:[A-Za-z0-9._-]+$ ]]; then
        echo "NOT VERIFIABLE, write it as \${REGISTRY_IMAGE}/<name>:<tag>: $ref" >&2
        failed=1
        continue
    fi
    image="${prefix}/${ref#*\}/}"
    if [ "$list" = 1 ]; then
        echo "$image"
        continue
    fi
    if out=$(cosign verify --key "$key" --rekor-threshold=0 "$image" 2>&1); then
        echo "signed: $image"
    else
        echo "NOT SIGNED by the cosign key: $image" >&2
        echo "$out" | grep -v '^WARNING' | tail -2 >&2 || true
        failed=1
    fi
done
exit "$failed"
