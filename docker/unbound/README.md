# Unbound DNS image

Unbound built from source with its own OpenSSL. It validates DNSSEC and
forwards every query to Quad9 over DNS-over-TLS; it does not recurse from the
root. Pi-hole is its only client: Unbound listens on `127.0.0.1:5335`, and both
containers use the host network of the same LXC ([compose file][compose]).

[compose]: ../../services/pihole/docker-compose.yml

## Layout

```text
Dockerfile                      # OpenSSL -> Unbound -> Debian slim runtime
data/
├── unbound.sh                  # Entrypoint: writes dynamic.conf, starts Unbound
└── opt/unbound/etc/unbound/
    ├── unbound.conf            # Main config, annotated
    └── forward-records.conf    # DNS-over-TLS upstreams
```

`dynamic.conf` is generated at every container start and is not in Git.
`unbound.conf` includes it together with `forward-records.conf`.

## Configuration

What each setting does, and whether it differs from Unbound's default, is
annotated in `unbound.conf`. The points that are easy to get wrong:

- **Upstream**: only Quad9 (`9.9.9.9` and `149.112.112.112`, port 853) is
  active. Cloudflare is in `forward-records.conf` as a commented-out second
  provider.
- **No rate limiting**: `ratelimit` has no effect while Unbound forwards.
  Pi-hole limits its clients (`FTLCONF_dns_rateLimit_*`).
- **Local names**: `example.com` and private reverse zones never reach Unbound;
  Pi-hole sends them to Technitium.

### Resource tuning

`unbound.sh` writes thread count, cache slabs and cache sizes to
`dynamic.conf`:

```text
reserved     = max(256 MB, memory / 10)
cache budget = (memory - reserved) * UNBOUND_CACHE_PERCENTAGE / 100
split        = 50% rrset, 25% msg, 10% key, 15% negative
```

| Variable | Default | Meaning |
| --- | --- | --- |
| `UNBOUND_CACHE_PERCENTAGE` | `40` | Share of the memory for caches, 1 to 90 |
| `UNBOUND_THREADS` | `nproc` | Resolver threads |

`memory` is the memory limit of the container. Without one the script reads
`/proc/meminfo`, which inside an LXC shows the memory of the Proxmox host, not
of the LXC. `nproc` can report the host's CPUs in the same way. The compose
file therefore sets `mem_limit: 1g` and `UNBOUND_THREADS: "2"`, which gives a
cache budget of about 307 MB. The start of the container log shows the values
in use.

### Change a setting

Both nodes bind-mount `unbound.conf` and `forward-records.conf` read-only from
this repo, so a config change needs no image build:

1. Edit the file under `data/opt/unbound/etc/unbound/`.
2. Commit on a branch, open an MR and merge it once its pipeline is green.
3. `GitOps Apply` restarts `unbound-1`, then `unbound-2`: both files are
   `config_files` of the pihole stacks with `requires = "Restart"`, and the
   stacks run in waves 1 and 2.

A malformed file stops Unbound at the start, and the second node follows about
30 seconds after the first. Check the log of `unbound-1` right after a merge.

## Build

CI builds, scans, pushes and signs the image when the `Dockerfile`,
`.dockerignore` or `data/` changes. By hand:

```bash
docker build -t unbound:test docker/unbound   # from the repo root
```

The versions are the `ARG`s at the top of the `Dockerfile`. Each tarball has a
pinned SHA256 next to it, so a `--build-arg` with another version fails the
checksum. Renovate moves both with `scripts/renovate-update-sha256.sh`, which
also works by hand:

```bash
scripts/renovate-update-sha256.sh unbound <new-version>
```

### Source verification

| Source | SHA256 pin | PGP signature |
| --- | --- | --- |
| OpenSSL | yes | yes, against the `OPGP_OPENSSL_*` keys in the `Dockerfile` |
| Unbound | yes | yes, against `data/nlnetlabs-releases-g2.asc` |

The pin has to match the checksum the project publishes when the version is
bumped. The build then checks both the pin and the signature.

## Test

On a Pi-hole host (`<N>` is 1 or 2):

```bash
# Config syntax
docker exec unbound-<N> unbound-checkconf

# DNSSEC: the first answer ends in "(secure)", the second is SERVFAIL
docker exec unbound-<N> unbound-host -v \
  -C /opt/unbound/etc/unbound/unbound.conf sigok.verteiltesysteme.net
docker exec unbound-<N> drill @127.0.0.1 -p 5335 dnssec-failed.org

# Upstreams, status and cache hits
docker exec unbound-<N> unbound-control list_forwards
docker exec unbound-<N> unbound-control status
docker exec unbound-<N> unbound-control stats_noreset
```
