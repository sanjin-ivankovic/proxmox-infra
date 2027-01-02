# OpenTofu projects — proxmox-infra

<!-- markdownlint-disable MD013 MD060 -->

Five independent OpenTofu projects, each with its own state in a shared
Cloudflare R2 bucket (each project's `backend.tf`):

| Project | What it provisions |
| --- | --- |
| [`lxc/`](lxc/) | LXC containers (service hosts running Docker; the `komodo` LXC) |
| [`talos/`](talos/) | Talos Linux VMs for the homelab Kubernetes cluster |
| [`unifi/`](unifi/) | UniFi networks, Wi-Fi, firewall zones and policies |
| [`backup/`](backup/) | PVE vzdump backup jobs; guest VMIDs come from the `lxc` and `talos` state |
| [`vault/`](vault/) | HashiCorp Vault mounts, audit device, policies and auth methods |

The retired Windows-VMs project is archived under
[`.archive/terraform/windows-vms/`](../.archive/terraform/windows-vms/).

> See [`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) for the full
> three-phase IaC picture (OpenTofu → Ansible → Komodo). The shared
> Makefile is [`Makefile.common`](Makefile.common), described in
> [`docs/TERRAFORM.md`](../docs/TERRAFORM.md).

## Layout

Each project is fully self-contained:

- `*.tf` — resources, variables, outputs and providers
- `backend.tf` — R2 state, key `<project>/terraform.tfstate`
- `Makefile` — the per-project target wrapper
- secrets — none on disk: [`scripts/tofu.py`](../scripts/tofu.py) reads them
  from Vault (`kv/terraform/*`) for plan and apply
- `instances/*.auto.tfvars` — host definitions (`lxc`, `talos`)
- `modules/` — the project's own module (`lxc`, `talos`)
- `generated/` — untracked: state backups and saved plans

## Quick start

```bash
cd terraform/<project>     # lxc | talos | unifi | backup | vault
vault login -method=userpass username=<you>
make init                  # tofu init
make plan                  # preview
make apply                 # deploy
```

After apply, hand off to Ansible:

```bash
make -C ansible inventory-graph                  # the live (dynamic) inventory
make -C ansible host-bootstrap HOST=<h>          # LXC
make -C ansible/talos deploy-full                # Talos
```

The Ansible inventory is **dynamic** — it reads live OpenTofu state via
`tofu state pull` on every run, so there is nothing to "generate"
post-apply and no static `inventory/*-hosts.yml` files to maintain.
See [`../docs/ANSIBLE.md#inventory`](../docs/ANSIBLE.md#inventory).

## Why separate projects?

- **Isolation** — each project owns its own state; a destroy in one
  can't touch the others.
- **Independence** — deploy, update, or destroy each project on its own
  schedule.
- **Clarity** — the LXC project doesn't carry any VM concepts and vice
  versa.

The cost is a little duplication in `backend.tf` / `providers.tf`
across projects, which is fine.

## Shared bits

- **SSH keys** — `lxc` writes per-host keys to
  `~/.ssh/<hostname>_id_ed25519`. The dynamic Ansible inventory finds
  them by hostname. Talos has no SSH.
- **Backend** — one R2 bucket, `terraform-state`, read with the AWS
  profile `r2-terraform`; each project's `backend.tf` names its key.

## See also

- [`docs/ARCHITECTURE.md`](../docs/ARCHITECTURE.md) — three-phase IaC
  overview
- [`docs/TERRAFORM.md`](../docs/TERRAFORM.md): how the shared
  Makefiles are built; `make help` lists the targets
- [`lxc/README.md`](lxc/README.md),
  [`talos/README.md`](talos/README.md) — per-project details
- [`.archive/README.md`](../.archive/README.md) — what was retired
  (Linux VMs, Windows VMs, K3s, pre-Komodo deploy framework, …)
