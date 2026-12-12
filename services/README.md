# Services

<!-- markdownlint-disable MD013 MD060 -->

This directory holds the `docker-compose.yml` for each service that runs
on a Proxmox LXC. Deployment is handled by [Komodo](https://komo.do) — the
**stack** that ties each compose file to its host + env lives in
[`komodo/stacks.toml`](../komodo/stacks.toml).

See [`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) for the full
deploy flow and the secrets model.

## Layout

```text
services/
├── pihole/              # Pi-hole — filtering DNS (HA pair), lists, updatelists config
├── technitium/          # Technitium — authoritative DNS (HA pair)
├── bitwarden/           # Vaultwarden / Bitwarden self-host
├── paperless-ngx/       # Document management
├── semaphore/           # Semaphore (Ansible UI)
├── gitlab/              # GitLab CE — Git forge (serves source.example.com)
├── gitlab-runner/       # GitLab CI runner (dedicated host)
├── vault/               # HashiCorp Vault — secret store; manual deploy, see docs/VAULT.md
└── _templates/
    ├── docker-compose.yml.example   # starter compose
    ├── komodo-stack.toml.example    # starter [[stack]] entry
    ├── unbound.example              # the active forwarder block, to revert to
    ├── unbound-recursive.example    # reserve: swap in for the Pi-hole forwarder
    └── dnscrypt-proxy.example       # reserve: swap in for the Pi-hole forwarder
```

## Per-service convention

Only `docker-compose.yml` is **required** in each service directory. A
service's host placement lives in
[`komodo/stacks.toml`](../komodo/stacks.toml) as the stack's `server` and
`file_paths` fields; HA pairs are ordered by wave tags and `after` (see
below).

`.env` files are not committed (gitignored). Real values come from one of
two places, depending on whether they're secret — see below.

## Env: `[[VARIABLE]]` vs `[[SECRET]]`

Both are referenced from the stack's `environment` block as `[[NAME]]`
interpolation, but they live in very different places:

| Tier | Where it lives | Example |
| --- | --- | --- |
| **Variable** (non-secret) | [`komodo/variables.toml`](../komodo/variables.toml) — committed to git | `[[TZ]]`, `[[APPDATA_DIR]]`, `[[REGISTRY_IMAGE]]` |
| **Secret** (host-local) | Each periphery's `[secrets]` block, rendered by [`ansible/roles/komodo_periphery`](../ansible/roles/komodo_periphery/) from HashiCorp Vault (`kv_<service>`) → `host_vars/<svc>.yml`. **Never** stored in Komodo Core. | `[[BW_DB_PASSWORD]]`, `[[GITLAB_RUNNER_TOKEN]]` |

The secret index + the "how to add a secret" recipe lives in
[`../docs/ANSIBLE.md#secrets`](../docs/ANSIBLE.md#secrets).

## Adding a new service

1. **Compose file** — `services/<name>/docker-compose.yml` (copy
   `_templates/docker-compose.yml.example`).
2. **Komodo Variables** (optional, only if you need new shared pins) —
   add `[[variable]]` entries to [`komodo/variables.toml`](../komodo/variables.toml).
3. **Secrets** (if the service has any) — store them in Vault under
   `kv/proxmox-infra/<name>` and add its `kv_<name>` lookup to
   `ansible/inventory/group_vars/all/secrets.yml`, then create
   [`ansible/inventory/host_vars/<name>.yml`](../ansible/inventory/host_vars/)
   mapping them into `komodo_periphery_secrets`.
4. **Komodo stack** — copy `_templates/komodo-stack.toml.example` into
   [`komodo/stacks.toml`](../komodo/stacks.toml), set `name`, `server`,
   `file_paths`, and the `environment` block. If the host is new, also
   add a `[[server]]` to [`komodo/servers.toml`](../komodo/servers.toml).
5. **Merge through an MR.** Once the `main` pipeline passes, its last job starts GitOps Apply,
   which re-reads the TOML; if the host has a periphery installed, it
   deploys.

The full per-host setup sequence (provision LXC, install agent, etc.) is
in the top-level [`README.md`](../README.md) Quick Start.

## HA pairs

The filtering resolvers and `technitium-1`/`technitium-2` roll out
primary-then-secondary on every push: primaries are `wave-1` and
secondaries `wave-2` with `after` their primary, so `GitOps Apply`
([`komodo/procedures.toml`](../komodo/procedures.toml)) never restarts both
members of a pair at once. Both members deploy the same compose; the
per-node values are in each stack's `environment`
([`komodo/README.md`](../komodo/README.md#ha-pairs)).
