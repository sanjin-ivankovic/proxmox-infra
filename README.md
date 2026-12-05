# 🚀 Proxmox Infrastructure as Code

<!-- markdownlint-disable MD013 MD060 -->

[![OpenTofu](https://img.shields.io/badge/OpenTofu-1.13+-FFDA18.svg?style=for-the-badge&logo=opentofu)](https://opentofu.org/)
[![Ansible](https://img.shields.io/badge/Ansible-2.20+-EE0000.svg?style=for-the-badge&logo=ansible)](https://www.ansible.com/)
[![Proxmox](https://img.shields.io/badge/Proxmox-VE-E57000.svg?style=for-the-badge&logo=proxmox)](https://www.proxmox.com/)
[![Komodo](https://img.shields.io/badge/Komodo-Service%20Deployment-3ddc84.svg?style=for-the-badge)](https://komo.do)
[![GitOps](https://img.shields.io/badge/GitOps-Enabled-4CAF50.svg?style=for-the-badge)](https://www.gitops.tech/)
[![Renovate](https://img.shields.io/badge/Renovate-Enabled-1A1F6C.svg?style=for-the-badge&logo=renovate)](https://docs.renovatebot.com/)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED.svg?style=for-the-badge&logo=docker)](https://docs.docker.com/compose/)

Infrastructure as Code for a homelab Proxmox cluster: LXC containers,
and a Talos Kubernetes cluster — provisioned with OpenTofu,
configured with Ansible, with services deployed via [Komodo](https://komo.do).

Three-phase workflow: **OpenTofu** provisions → **Ansible** configures →
**Komodo** deploys.

---

## 📋 Table of Contents

<!-- markdownlint-disable MD051 -->

- [Quick Start](#-quick-start)
- [Architecture](#-architecture)
- [Project Structure](#-project-structure)
- [Prerequisites](#-prerequisites)
- [Common Operations](#-common-operations)
- [Develop](#-develop)
- [Documentation](#-documentation)
- [License](#-license)

<!-- markdownlint-enable MD051 -->

---

## ⚡ Quick Start

```bash
# 1️⃣ Provision infrastructure with OpenTofu
cd terraform/lxc                          # or terraform/talos
make apply                                # creates LXCs/VMs on Proxmox + generates per-host SSH keys

# 2️⃣ Inspect inventory (dynamic — reads live TF state)
cd ../../ansible
make inventory-graph                      # show hosts grouped by Proxmox tags

# 3️⃣ One-time host setup (bootstrap as root, configure as maintainer)
make host-bootstrap HOST=<hostname>       # accepts the new host key, creates maintainer, hardens SSH (root login then disabled)
make host-configure HOST=<hostname>       # installs Docker, prepares /srv/docker/

# 4️⃣ Install the Komodo Periphery agent and the monitoring agent
make periphery-install HOST=<hostname>
make monitoring-install HOST=<hostname>

# 5️⃣ Deploy services (automatic on merge, once CI passes)
git push -u origin HEAD                   # open an MR; on merge: CI → deploy:stacks → GitOps Apply → docker compose up
```

The first four steps are **per-host one-time** setup. After that, every
merge to `main` of `example-org/proxmox-infra` has Komodo Core re-read
[`komodo/stacks.toml`](komodo/) and redeploy affected stacks once the
pipeline passes.
[Architecture overview →](docs/ARCHITECTURE.md)

---

## 🏗️ Architecture

```text
OpenTofu  ──▶  Ansible  ──▶  Komodo
provisions     configures      deploys
LXCs + VMs     hosts           services
```

| Phase | Tool | Source of truth |
| --- | --- | --- |
| **1. Provision** | OpenTofu | [`terraform/`](terraform/) — 5 projects: `lxc`, `talos`, `unifi`, `backup`, `vault` |
| **2. Configure** | Ansible (dynamic inventory) | [`ansible/`](ansible/) — playbooks + roles (`common_*`, `komodo_*`, `talos_cluster`) |
| **3. Deploy** | Komodo Core + Periphery agents | [`komodo/`](komodo/) — TOML resource sync ([`servers.toml`](komodo/servers.toml), [`variables.toml`](komodo/variables.toml), [`stacks.toml`](komodo/stacks.toml)) |

**See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for the canonical
deep-dive** — flow diagrams, the secrets model
(`[[VARIABLE]]` vs host-local `[[SECRET]]`), the per-phase
responsibilities, and the [Decommission map](docs/ARCHITECTURE.md#decommission-map).

### What runs where

- **Komodo Core + FerretDB v2** — the `komodo` LXC (`10.140.0.14`),
  managed by [`ansible/roles/komodo_core`](ansible/roles/komodo_core/).
  UI at [`https://komodo.example.com`](https://komodo.example.com). The route
  carries no edge auth middleware — Komodo authenticates callers with its own
  built-in login, and CI's procedure trigger reaches `/listener` directly.
- **Komodo Periphery** — one agent per service LXC, port `:8120`,
  managed by [`ansible/roles/komodo_periphery`](ansible/roles/komodo_periphery/).
  Receives Core-signed work over the Noise transport.
- **Lint + custom Docker image build/sign** — GitLab CI
  ([`.gitlab-ci.yml`](.gitlab-ci.yml)). Builds + cosign-signs `pihole`,
  `unbound`, `unbound-recursive`, `dnscrypt-proxy` images on push.

---

## 📂 Project Structure

```text
proxmox-infra/
├── .archive/                        # retired components — see .archive/README.md
├── .ci/
│   ├── docker/                      # CI image Dockerfile
│   └── sanitize/                    # public-mirror sanitize config
├── ansible/
│   ├── ansible.cfg                  # remote_user=maintainer, inventory=terraform_state_inventory.py
│   ├── Makefile                     # vault-edit, inventory-graph, ping
│   ├── docs/                        # INVENTORY, SECRETS, KOMODO, MAKEFILES, TROUBLESHOOTING
│   ├── inventory/
│   │   ├── terraform_state_inventory.py   # dynamic inventory — reads live TF state
│   │   ├── group_vars/all/{vars,vault}.yml
│   │   └── host_vars/<host>.yml           # per-host overrides (komodo_periphery_secrets, OS overrides)
│   ├── lxc/                         # Makefile for LXC operations (host-bootstrap, host-configure, periphery-install)
│   ├── talos/                       # Makefile for Talos cluster operations (talosctl-driven)
│   ├── playbooks/{site,hosts,komodo,talos}/  # site.yml + uniform host/komodo/talos playbooks
│   └── roles/                       # common_{system,users,ssh,docker,podman}, komodo_{core,periphery}, talos_cluster
├── docs/
│   └── ARCHITECTURE.md              # canonical "how it works today"
├── komodo/                          # Komodo Resource Sync (servers, variables, stacks, resource-sync)
├── services/                        # docker-compose.yml per service; see services/README.md
│   ├── pihole/                      # Pi-hole HA pair (DNS filtering), lists, updatelists config
│   ├── technitium/                  # Technitium HA pair (authoritative DNS)
│   ├── bitwarden/
│   ├── paperless-ngx/
│   ├── semaphore/
│   └── _templates/
├── terraform/                       # 5 OpenTofu units (lxc, talos, unifi, backup, vault)
│   ├── Makefile.common              # targets shared by every unit
│   ├── Makefile.hosts               # import + SSH targets for lxc and talos
│   ├── lxc/                         # LXC containers (service hosts + komodo)
│   ├── talos/                       # Talos Kubernetes cluster VMs
│   └── unifi/                       # UniFi network as code
└── docker/                          # Custom Docker images built in CI (pihole, unbound, dnscrypt-proxy)
```

---

## 📋 Prerequisites

### Control machine (your laptop)

- **OpenTofu** 1.10+
- **Vault CLI** — plan and apply read their secrets from Vault
- **Ansible** 2.20+
- **jq** — JSON processor (inventory inspection)
- **SSH client** + **Git**

```bash
# macOS via Homebrew
brew install opentofu vault ansible jq
```

### Proxmox VE

- **Proxmox VE** 9.0+ with an API token (Datacenter → Permissions → API Tokens)
- **Debian 13 LXC template** available locally (Local → CT Templates)
- Network connectivity from the cluster to Cloudflare R2 (OpenTofu state backend)

### Komodo Core (one time)

The `komodo` LXC is provisioned by
[`terraform/lxc/instances/lxc.auto.tfvars`](terraform/lxc/instances/lxc.auto.tfvars)
and brought up by
[`ansible/playbooks/komodo/core.yml`](ansible/playbooks/komodo/core.yml)
(`make -C ansible komodo-install`).
A GitLab service account named `komodo` with read access to
`example-org/proxmox-infra` is required (the token is stored as
`kv/proxmox-infra/komodo-core` `gitlab_token`). See
[`docs/ANSIBLE.md#komodo--operator-runbook`](docs/ANSIBLE.md#komodo--operator-runbook) for the full
runbook.

---

## 🔧 Common Operations

### Add a new LXC service

1. Append the instance to
   [`terraform/lxc/instances/lxc.auto.tfvars`](terraform/lxc/instances/lxc.auto.tfvars)
   (include `"docker"` in `tags`).
2. `make -C terraform/lxc apply`.
3. `make -C ansible host-bootstrap HOST=<name>`
   then `host-configure HOST=<name>`.
4. `make -C ansible periphery-install HOST=<name>`.
5. Create [`services/<name>/docker-compose.yml`](services/).
6. Add a `[[server]]` and `[[stack]]` to
   [`komodo/servers.toml`](komodo/servers.toml) and
   [`komodo/stacks.toml`](komodo/stacks.toml). For secrets, add the
   matching vault key + `host_vars/<name>.yml` — see
   [`docs/ANSIBLE.md#secrets`](docs/ANSIBLE.md#secrets).
7. Merge through an MR. Once the pipeline passes, Komodo reconciles and
   deploys.

### Day-to-day

```bash
vault login -method=userpass username=<you> # secrets: HashiCorp Vault (docs/VAULT.md)
make -C ansible vault-edit                   # Ansible vault: bootstrap tier only
make -C ansible inventory-graph              # snapshot of all hosts/groups
make -C ansible host-bootstrap HOST=…        # one-time host bootstrap
make -C ansible host-configure HOST=…        # one-time host configure
make -C ansible periphery-install HOST=…     # install Komodo periphery agent
make -C ansible komodo-install           # (re)deploy the komodo control plane
```

Full Makefile reference:
[`docs/ANSIBLE.md#makefile-reference`](docs/ANSIBLE.md#makefile-reference).

### Troubleshooting

See [`docs/ANSIBLE.md#troubleshooting`](docs/ANSIBLE.md#troubleshooting)
for the live failure-mode index (Debian-12 hosts, Komodo handshake,
periphery key rotation, Tofu lockfile maintenance, etc.).

---

## 🤝 Develop

```bash
make setup   # pre-commit hooks and development dependencies
make help    # root targets; ansible/ and terraform/*/ have their own
```

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for workflow, branch conventions,
and commit-message format (Conventional Commits, signed commits, the
pre-commit hooks suite). Bug fixes and improvements welcome — open an
issue or PR on [source.example.com/example-org/proxmox-infra](https://source.example.com/example-org/proxmox-infra).

---

## 📚 Documentation

### Core

- [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) — canonical
  "how it works today" (3-phase flow, secrets model, decommission map).
- [`komodo/README.md`](komodo/README.md) — Komodo resource model
  (TOML files, env interpolation, HA pairs).
- [`services/README.md`](services/README.md) — what `services/` holds and
  how to add one.
- [`CONTRIBUTING.md`](CONTRIBUTING.md) — workflow, commit conventions.

### Ansible

- [`ansible/README.md`](ansible/README.md) — overview + role tree.
- [`docs/ANSIBLE.md#inventory`](docs/ANSIBLE.md#inventory) — dynamic
  inventory script + maintainer/root user model.
- [`docs/ANSIBLE.md#secrets`](docs/ANSIBLE.md#secrets) — Vault flow +
  full per-service vault key index.
- [`docs/ANSIBLE.md#komodo--operator-runbook`](docs/ANSIBLE.md#komodo--operator-runbook) — operator runbook
  for deploying Core, periphery, and the key handshake.
- [`docs/ANSIBLE.md#makefile-reference`](docs/ANSIBLE.md#makefile-reference) — every Make
  target in `ansible/`.
- [`docs/ANSIBLE.md#troubleshooting`](docs/ANSIBLE.md#troubleshooting) —
  incident-derived failure → fix index.

### OpenTofu

- [`terraform/README.md`](terraform/README.md) — OpenTofu projects overview.
- [`docs/TERRAFORM.md`](docs/TERRAFORM.md) —
  consolidated Makefile reference across all projects.
- Per-project: [`terraform/lxc/README.md`](terraform/lxc/README.md),
  [`terraform/talos/README.md`](terraform/talos/README.md).

### Archive

- [`.archive/README.md`](.archive/README.md) — index of everything
  retired (CI eras, K3s, Windows VMs, pre-Komodo deploy framework,
  Pi-hole/Unbound).

### External

- [Proxmox VE Documentation](https://pve.proxmox.com/pve-docs/)
- [bpg/proxmox OpenTofu provider](https://registry.opentofu.org/providers/bpg/proxmox)
- [Komodo Documentation](https://komo.do/docs)
- [Talos Linux Documentation](https://www.talos.dev/latest/)
- [Ansible Documentation](https://docs.ansible.com/)
- [GitOps Principles](https://www.gitops.tech/)

---

## 📄 License

MIT, see [LICENSE](LICENSE).

---

**⭐ Star the repo on GitLab if you find it useful.**
