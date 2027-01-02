# os_patch

Gated OS patching for a **single host**: preflight → snapshot → apt → reboot →
verify → report.

Fleet concerns — HA pair ordering, waves, exclusions — belong to the calling
playbook (`playbooks/hosts/patch.yml`), not here.

## Why not `common_system`

`common_system` can run `apt dist-upgrade` (only `bootstrap.yml` enables it),
but its apt task is entangled with package installs and OS version asserts.
This role has `dependencies: []`, like every role here, so patching never
triggers a provisioning side effect.

## Safety defaults

- `os_patch_reboot_allowed: false` — a reboot is opt-in per run.
- A reboot is required when `/run/reboot-required` exists. On Debian the
  `dbus` package writes it on every upgrade; a libc6 or OpenSSL upgrade alone
  does not, so services keep the old library until they restart.
- `os_patch_snapshot_enabled: false` — snapshots need the Proxmox API options.
- Preflight refuses to patch a host with failed units or under
  `os_patch_min_free_disk_mb` free on `/`.
- Verify **asserts**; a failure stops the calling wave before it reaches an HA
  partner. Failed units are compared against the pre-patch set, so it fires on
  units patching broke rather than ones already failing.

## Key variables

| Variable | Default | Description |
| --- | --- | --- |
| `os_patch_reboot_allowed` | `false` | Permit a reboot when required |
| `os_patch_snapshot_enabled` | `false` | Snapshot before patching |
| `os_patch_min_free_disk_mb` | `512` | Preflight disk gate |
| `os_patch_docker_settle_timeout` | `180` | Container recovery wait |
| `os_patch_report_dir` | `/var/log/os-patch` | Run reports |

Snapshots additionally need `vmid` (emitted by the dynamic inventory) plus
`os_patch_proxmox_api_url`, `_token_id` and `_token_secret`, set in
`inventory/group_vars/all/patching.yml` from Vault. The token needs
`VM.Snapshot` on the guests. A failed snapshot stops the host before patching;
the newest `os_patch_snapshot_keep` (2) are kept.

## Hosts outside the waves

`os_patch_excluded_hosts` holds two hosts, and neither is in a `patch_*`
group, so `make -C ansible patch-apply HOST=semaphore` patches nothing:

- `semaphore` runs the automation. A reboot would kill the task and leave the
  fleet half-patched with no report.
- `vault` is sealed after every restart until it is unsealed by hand.

The [`security_updates`](../security_updates/README.md) role installs their
Debian security updates daily. Docker, the other Debian updates and the reboot
are done by hand over SSH: `sudo apt update && sudo apt full-upgrade`. Do it on
`semaphore` when no task is running, and on `vault` when you can unseal it
afterwards (`docs/VAULT.md`).

Patching stays on the installed Debian release; a release upgrade is
separate manual work.
