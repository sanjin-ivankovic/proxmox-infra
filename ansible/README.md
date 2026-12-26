# Ansible — proxmox-infra

<!-- markdownlint-disable MD013 MD060 -->

[![Komodo](https://img.shields.io/badge/Komodo-Service%20Deployment-3ddc84.svg)](https://komo.do)

The Ansible part of the homelab's three-phase workflow —
**OpenTofu provisions → Ansible configures → Komodo deploys**. It
bootstraps Debian LXC hosts, installs Docker, deploys
the Komodo control plane, and manages the Talos cluster lifecycle.

> Canonical architecture doc: [`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md).
> Ansible deep-dive (inventory, secrets, Komodo runbook, troubleshooting):
> [`docs/ANSIBLE.md`](../docs/ANSIBLE.md).

## Quick start

```bash
# Inspect / validate the dynamic inventory (reads live OpenTofu state)
make inventory-graph
make inventory-doctor

# Per-host setup (bootstrap forces root; everything else connects as maintainer)
make host-bootstrap HOST=<host>
make host-configure HOST=<host>
make periphery-install HOST=<host>     # base + Komodo Periphery agent

# Komodo Core itself
make komodo-install

# Komodo version bumps (the Komodo role only; Core first)
make komodo-update
make periphery-update [HOST=<host>]

# Ansible vault (bootstrap tier only; secrets are in HashiCorp Vault)
make vault-edit
```

`make help` lists every target. Deep Talos operations live in the Talos
sub-Makefile — `make -C talos help` (or `make talos T=<target>`).

## Role resolution

Playbooks call roles by bare name; `roles_path` in `ansible.cfg` resolves
them from `./roles`, so a change to a role takes effect on the next run with
no build step. The master host playbook is `playbooks/site.yml`. Every role
ships a
`meta/argument_specs.yml`, so role inputs are type-validated at the start of
execution instead of silently falling back to defaults.

## Inventory (dynamic)

The inventory is computed on every run by
[`inventory/terraform_state_inventory.py`](inventory/terraform_state_inventory.py),
which calls `tofu state pull` against `terraform/lxc`
and emits hosts named by real hostname, grouped by Proxmox tags — no committed
static inventory files for the SSH fleet.

```bash
make inventory-graph    # human-readable group tree
make inventory-list     # JSON dump (every host with vars)
make inventory-doctor   # validate tofu, per-host IP + SSH key, name collisions
```

Semaphore uses `INVENTORY_SOURCE=snapshot`: the committed
[`inventory/hosts.snapshot.json`](inventory/hosts.snapshot.json), re-rendered
with `make semaphore-files` (the doctor flags a stale one).
`INVENTORY_CACHE=1` caches the host records (never the state) in
`~/.cache/proxmox-infra` for faster repeat runs. Talos nodes use a static inventory
([`inventory/talos/hosts.yml`](inventory/talos/hosts.yml)) with
`ansible_connection: local`. See [`docs/ANSIBLE.md`](../docs/ANSIBLE.md) for the
state → groups → hostvars mapping and the maintainer/root connection-user model.

## Roles

[`roles/README.md`](roles/README.md) lists every role and what a host needs
before it. No role pulls in another; the playbooks set the order.

## Playbooks

All hosts are Debian LXCs configured by **one uniform
set** under `playbooks/hosts/`, plus the Komodo playbooks. The master
[`playbooks/site.yml`](playbooks/site.yml) groups them by tag.

| Playbook | What it does | Connection user |
| --- | --- | --- |
| [`hosts/bootstrap.yml`](playbooks/hosts/bootstrap.yml) | Create maintainer, copy SSH key, harden SSH | **root** (play var) |
| [`hosts/configure.yml`](playbooks/hosts/configure.yml) | `system.yml` on every host, then `docker.yml` | maintainer |
| [`hosts/system.yml`](playbooks/hosts/system.yml) | Base packages and OS settings | maintainer |
| [`hosts/docker.yml`](playbooks/hosts/docker.yml) | Docker CE on `docker`-tagged hosts | maintainer |
| [`hosts/authorized-keys.yml`](playbooks/hosts/authorized-keys.yml) | Authorize the shared automation key | maintainer |
| [`hosts/monitoring-agent.yml`](playbooks/hosts/monitoring-agent.yml) | node_exporter, cAdvisor and Alloy on Docker hosts | maintainer |
| [`hosts/hashicorp-vault.yml`](playbooks/hosts/hashicorp-vault.yml) | TLS certificate and appdata for the Vault stack | maintainer |
| [`hosts/agents.yml`](playbooks/hosts/agents.yml) | Komodo Core, Periphery and monitoring agent at their pinned versions (weekly) | maintainer |
| [`hosts/patch.yml`](playbooks/hosts/patch.yml) | OS patching in waves | maintainer |
| [`hosts/pihole-reset.yml`](playbooks/hosts/pihole-reset.yml) | Wipe a Pi-hole node's query history, one node at a time | maintainer |
| [`hosts/verify.yml`](playbooks/hosts/verify.yml) | Health checks | maintainer |
| [`hosts/diagnostics.yml`](playbooks/hosts/diagnostics.yml) | Diagnostic info dump | maintainer |
| [`hosts/restart-docker.yml`](playbooks/hosts/restart-docker.yml) | Restart the Docker daemon | maintainer |
| [`hosts/reboot.yml`](playbooks/hosts/reboot.yml) | Rolling reboot (one host at a time) | maintainer |
| [`hosts/shutdown.yml`](playbooks/hosts/shutdown.yml) | Graceful shutdown | maintainer |
| [`komodo/core.yml`](playbooks/komodo/core.yml) | Deploy Komodo Core (komodo host) | maintainer |
| [`komodo/periphery.yml`](playbooks/komodo/periphery.yml) | Install the Periphery agent (every other docker host) | maintainer |

`site.yml` tag groups: `deployment` (configure, authorized-keys, monitoring,
hashicorp-vault, verify), `operations` (diagnostics), `lifecycle`
(restart-docker). `bootstrap`, `patch`, `reboot` and `shutdown` run only when
named; `shutdown` also needs `-e shutdown_confirm=true`. `reboot`,
`shutdown` and `restart-docker` skip `os_patch_excluded_hosts`. Talos has its own
talosctl-driven stages plus three orchestrators
([`talos/deploy.yml`](playbooks/talos/deploy.yml),
[`operate.yml`](playbooks/talos/operate.yml),
[`lifecycle.yml`](playbooks/talos/lifecycle.yml)).

## Layout

```text
ansible/
├── ansible.cfg                 # inventory + roles_path + vault
├── Makefile + Makefile.d/      # single entry point (host/komodo/molecule targets) + includes
├── inventory/
│   ├── terraform_state_inventory.py   # dynamic inventory (+ --doctor)
│   ├── group_vars/{all/,filtering.yml,authoritative.yml} # globals + DNS pair secrets
│   ├── host_vars/<host>.yml           # per-host overrides (komodo_periphery_secrets)
│   └── talos/                         # static Talos inventory (local connection)
├── playbooks/
│   ├── site.yml                # master host orchestrator
│   ├── hosts/                  # uniform host lifecycle
│   ├── komodo/                 # core + periphery
│   └── talos/                  # stages + deploy/operate/lifecycle orchestrators
├── roles/                      # see roles/README.md
├── molecule/                   # role tests (common_system/users/ssh, os_patch)
└── talos/                      # talosctl working dirs + the Talos sub-Makefile
```

## Connection user model

- **Steady state**: `maintainer`. The inventory script emits `ansible_user: maintainer`
  for every SSH host; Talos hosts use `ansible_connection: local`.
- **Bootstrap**: `playbooks/hosts/bootstrap.yml` sets `ansible_user: root` as a
  play var (which outranks the inventory hostvar) to connect as root for the
  one-time setup. After bootstrap, root SSH is disabled by `common_ssh`.

## Secrets

Secrets live in HashiCorp Vault under `kv/proxmox-infra/<service>` and are read
by the `kv_<service>` lookups in
[`inventory/group_vars/all/secrets.yml`](inventory/group_vars/all/secrets.yml);
log in with `vault login -method=userpass` first. The Ansible vault next to it
(`vault.yml`, `make vault-edit`) keeps only the bootstrap tier. The secret
index and the "add a secret" recipe are in [`docs/ANSIBLE.md`](../docs/ANSIBLE.md);
logins and setup in [`docs/VAULT.md`](../docs/VAULT.md#ansible).

## See also

- [`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) — the canonical "how it works
  today" doc.
- [`docs/ANSIBLE.md`](../docs/ANSIBLE.md) — inventory, secrets, Komodo runbook,
  troubleshooting.
- [`molecule/README.md`](molecule/README.md) — role tests.
- [`komodo/README.md`](../komodo/README.md) — the Komodo resource model.
