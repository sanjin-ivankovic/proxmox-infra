# OpenTofu

Operational reference for the OpenTofu layer of proxmox-infra.

## OpenTofu Makefile Reference

<!-- markdownlint-disable MD013 MD060 -->

How the OpenTofu units (`lxc`, `talos`, `unifi`, `backup`, `vault`) are driven. All
five share one target surface; the Proxmox host units add import helpers. See
[Per-unit differences](#per-unit-differences).

> Each unit is a plain OpenTofu root module with its own `backend.tf`
> (Cloudflare R2, key `<unit>/terraform.tfstate`) and `providers.tf`. The
> Makefiles run `tofu` through [`scripts/tofu.py`](../scripts/tofu.py), which
> adds the unit's secrets from Vault.
>
> See also: [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) for
> the three-phase IaC picture (OpenTofu → Ansible → Komodo).

### Quick start

```bash
cd terraform/<unit>/       # lxc | talos | unifi | backup | vault

vault login -method=userpass username=<you>   # secrets come from Vault
make init                  # once per machine
make plan                  # preview
make apply                 # apply (asks for confirmation)
make help                  # every target with its usage
```

The Ansible inventory reads live OpenTofu state on the laptop, so no step
is needed for local runs. After an apply that adds, removes or re-IPs a
host, run `make -C ansible semaphore-files` and commit the snapshot for
Semaphore. See [Ansible inventory](ANSIBLE.md#inventory).

### Requirements

- `tofu` ≥ 1.10 (the backend uses `use_lockfile`)
- `jq` (for `ssh-commands`)

### How the Makefiles are built

Every unit includes [`terraform/Makefile.common`](../terraform/Makefile.common):
init, plan, apply, targeted apply and destroy, validate and fmt, state
operations with automatic backups, and `drift-detect`. The Proxmox units
(`lxc`, `talos`) also include
[`terraform/Makefile.hosts`](../terraform/Makefile.hosts) for imports; `lxc`
adds `ssh-commands`. Outside make, run `../../scripts/tofu.py <command>` in the
unit directory: it adds the unit's `instances/<unit>.auto.tfvars` and its
Vault secrets, so `../../scripts/tofu.py plan` matches `make plan`. Plain
`tofu` works for commands that take no variables (`state`, `output`).

### OpenTofu in CI

`scripts/tofu_ci.py` runs the `lxc`, `talos`, `backup` and `unifi`
units from GitLab CI. The `vault` unit stays on the laptop: planning it needs a
Vault admin token, so nothing checks it nightly: run
`make -C terraform/vault drift-detect` by hand. All three jobs share the
resource group `terraform`.

| Job | When | Credentials | Does |
| --- | --- | --- | --- |
| `drift:tofu` | schedule `SCHEDULE_TYPE=drift`, 05:30 (ci-components `.ci/schedules.yaml`) | `ci-terraform-drift` | plans the four CI units, then the inventory doctor with `--no-keys` (`hosts.snapshot.json` vs state; CI holds no host SSH keys); any change or failure fails the job and posts to ntfy topic `alerts` |
| `plan:tofu` | main push that changes `scripts/tofu.py`, `scripts/tofu_ci.py`, a unit's `.tf`, `.tfvars` or `.tftpl` files, or its `.terraform.lock.hcl` | `ci-terraform-drift` | plans the four CI units for review and says whether the apply would refuse |
| `apply:tofu` | manual and optional, after `plan:tofu`; stays clickable on that pipeline | `ci-terraform-apply` | re-plans with write credentials; if no plan deletes, replaces or forgets a resource or adds a guest, applies exactly those plans |

Read-only runs use a PVEAuditor token (plus `TerraformStorageRead`, below), a
read-only R2 key and `-lock=false`;
the apply uses the `ci-apply@pve` token (the same roles as the laptop's
`terraform-prov@pve`) and an R2 key that can write. CI hands
`scripts/tofu.py` the PVE token path `kv/ci/<role>`; the laptop uses
`kv/terraform/proxmox`. `unifi` uses its normal `api_key` in both.

- Every CI plan covers the whole unit, never with `-target` or `-exclude`:
  "No changes" means no changes. A resource the read-only token cannot read
  fails the plan.
- PVE returns a storage definition (`GET /storage/{storage}`) only with
  `Datastore.Allocate` on that storage. The read-only user `ci-drift@pve`
  (PVEAuditor on `/`) therefore also holds the custom role
  `TerraformStorageRead` on `/storage/pbs-talos` alone. The role carries
  `Datastore.Audit` as well as `Datastore.Allocate`: a grant on a deeper path
  replaces what PVEAuditor passes down, and without Audit the storage drops
  out of `GET /storage` for this user. Its token `ci-drift@pve!drift` has
  `privsep 0`, so it carries exactly the user's rights. Creating, changing or
  deleting a storage definition checks `/storage`, which the user lacks. Deleting or pruning backups on `pbs-talos`
  goes to PBS as `backup@pbs!pve`, which has no prune or delete right there.
  A new `proxmox_storage_*` resource needs the same grant on its path before
  its first plan:

  ```bash
  # on the PVE host; the role add is needed once only
  pveum role add TerraformStorageRead --privs "Datastore.Audit Datastore.Allocate"
  pveum acl modify /storage/<storage> --users ci-drift@pve --roles TerraformStorageRead
  pveum user token permissions ci-drift@pve drift --path /storage/<storage>
  ```

- A new guest is created from the laptop (`host-lifecycle`): an LXC host's SSH
  key is written to `~/.ssh` by a `local-exec`, and on a runner that copy is
  lost.
- A delete, replace or forget is a laptop job too, for every unit.
- Plan files hold state (and `lxc` state holds every host's SSH private key),
  so they stay in a temporary directory of the job and are never artifacts.
- An output-only change counts as drift; an apply that changes only outputs
  clears it.

On drift, plan the unit on the laptop, then apply (here or from CI) or change
the configuration to match.

### Secrets

[`scripts/tofu.py`](../scripts/tofu.py) reads each unit's secrets from
HashiCorp Vault ([VAULT.md](VAULT.md)) with `vault kv get` and passes them to
`tofu` alone as `TF_VAR_*`, for the commands that evaluate variables (`plan`,
`apply`, `destroy`, `import`, `refresh`, `console`). Its `SECRETS` table maps
each Vault field to a variable. Nothing secret is written to disk. There are no
`terraform.tfvars.secret` files.

| Vault path | Fields | Units |
| --- | --- | --- |
| `kv/terraform/proxmox` | `api_token_id`, `api_token_secret` (`terraform-prov@pve`) | lxc, talos, backup |
| `kv/terraform/lxc` | `lxc_password` | lxc |
| `kv/terraform/backup` | `pbs_storage_password` (the `backup@pbs!pve` secret) | backup |
| `kv/terraform/unifi` | `api_key`, `wlan_passphrases` (SSID -> passphrase) | unifi |

`terraform/vault` has none: its provider uses the login token itself.

Those commands need a valid `vault login` and an unsealed Vault. A rotated
value is a `vault kv patch -mount=kv terraform/<path> <field>=-`, then
`make plan`. While Vault is sealed or down, no plan or apply runs: unseal it
first ([runbook](VAULT.md)). State commands and the Ansible inventory still
work. Running infrastructure is unaffected.

`make help` is the target reference; this page does not repeat it.

### Per-unit differences

| Aspect | `lxc` | `talos` | `unifi` | `backup` | `vault` |
| --- | --- | --- | --- | --- | --- |
| Manages | LXC service hosts | Talos KVM VMs | UniFi networks, Wi-Fi, firewall | PVE vzdump backup jobs | Vault mounts, audit, policies, auth methods |
| Host list | `instances/lxc.auto.tfvars` | `instances/talos.auto.tfvars` | (resources in `*.tf`) | read from the `lxc` and `talos` state | (resources in `*.tf`) |
| Import | `make import-lxc HOSTNAME=<h> VMID=<v>` | `make import-vm HOSTNAME=<h> VMID=<v>` | none | `../../scripts/tofu.py import proxmox_backup_job.<name> <job-id>` | `../../scripts/tofu.py import <addr> <path>` |
| Re-key a drifted VMID | `make reimport-lxc HOSTNAME=<h> VMID=<live>` | `make reimport-vm HOSTNAME=<h> VMID=<live>` | none | none | none |
| State address | `module.lxc[0].proxmox_virtual_environment_container.container["<h>"]` | `module.talos[0].proxmox_virtual_environment_vm.vm["<h>"]` | per resource | `proxmox_backup_job.<name>` | per resource |
| After apply | `make -C ansible host-bootstrap HOST=<h>` | `make -C ansible/talos deploy-full` | `make plan` shows no changes | `make plan` shows no changes | `make plan` shows no changes |

### Common workflows

#### Add a new host

1. Append an entry to `instances/<project>.auto.tfvars`.
2. `make plan` → review.
3. `make apply`.
4. `make -C terraform/backup plan apply` adds the new VMID to its backup job.
5. Hand off to Ansible — see [Ansible inventory](ANSIBLE.md#inventory); host
   setup runs from `make -C ansible host-bootstrap HOST=<h>` (Talos uses
   `make -C ansible/talos`).

#### Import an existing host

```bash
# LXC
make -C terraform/lxc import-from-proxmox VMID=<v>          # writes the tfvars entry
make -C terraform/lxc import-lxc HOSTNAME=<h> VMID=<v>

# Talos VM (set ip, gw and talos_role in the entry by hand)
make -C terraform/talos import-from-proxmox VMID=<v>
make -C terraform/talos import-vm HOSTNAME=<h> VMID=<v>
```

An imported LXC has no key pair in state yet, so the next apply generates one
and writes it over `~/.ssh/<hostname>_id_ed25519`. The container keeps
accepting only its old key: copy that file elsewhere before the apply, then use
it to add the new public key to the host's `authorized_keys`.

#### Change the IP, gateway or DNS of an LXC

Edit the entry in `terraform/lxc/instances/lxc.auto.tfvars`; the plan shows an
in-place update. **The apply restarts the container** if it is running, from the
laptop and from `apply:tofu` alike. A restarted Vault stays sealed until it is
unsealed ([runbook](VAULT.md)). The password and SSH keys are used only at
creation and are ignored afterwards.

#### Surgical destroy

```bash
# Drop one host without touching the rest
make destroy-target TARGET='module.lxc[0].proxmox_virtual_environment_container.container["<host>"]'
```

### Troubleshooting

#### `vault kv get` fails with `permission denied` or a connection error

The `vault login` token expired (8 h) or Vault is sealed:

```bash
vault login -method=userpass username=<you>
vault status                # Sealed: false
```

#### State lock stuck

A run killed mid-plan leaves `<key>.tflock` in the R2 bucket. The error
prints the lock ID; remove it only when no other run is active:

```bash
tofu force-unlock <LOCK_ID>
```

#### "Backend configuration changed" after a `backend.tf` edit

A changed backend block (bucket, key, `use_lockfile`) needs one re-init
per unit directory. With bucket and key unchanged, state is untouched:

```bash
make init-reconfigure
```

#### Import says "resource not found"

- Confirm the VMID exists: `pvesh get /nodes/<node>/lxc` (or `qemu`).
- Confirm the hostname in your `*.auto.tfvars` matches what Proxmox
  knows.
- For LXC, the resource path is `module.lxc[0].proxmox_virtual_environment_container.container["<hostname>"]`.

#### Drift on every plan

- Run `make refresh` first; if drift persists, inspect with
  `make state-show RESOURCE=<addr>` and reconcile by editing the tfvars
  or by `state mv` / `state rm` + re-import.

### File locations

| Path | Purpose |
| --- | --- |
| `instances/*.auto.tfvars` | Host definitions |
| `generated/backups/` | `make backup-state` snapshots |
| `generated/plans/` | Saved `tfplan` files |

### See also

- [`terraform/README.md`](../terraform/README.md) — projects index
- [`terraform/lxc/README.md`](../terraform/lxc/README.md),
  [`terraform/talos/README.md`](../terraform/talos/README.md)
- [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) — full IaC flow
- [Ansible inventory](ANSIBLE.md#inventory) — how
  the dynamic Ansible inventory consumes OpenTofu state
