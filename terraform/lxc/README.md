# terraform/lxc — LXC service hosts

<!-- markdownlint-disable MD013 -->

Creates the LXC containers on Proxmox VE with the
[`bpg/proxmox`](https://search.opentofu.org/provider/bpg/proxmox/latest)
provider, and one ED25519 key pair per container. Workflows and
troubleshooting: [docs/TERRAFORM.md](../../docs/TERRAFORM.md). Targets:
`make help`.

## Files

| Path | Contents |
| --- | --- |
| `instances/lxc.auto.tfvars` | One entry per container: VMID, IP, MAC, sizing, tags |
| `variables.tf` | The entry's fields, defaults and validation |
| `main.tf` | Passes the entries, keyed by hostname, to the module |
| `modules/lxc-instance/` | The container, its key pair and the key files |
| `outputs.tf` | `container_details` (read by [`backup`](../backup/)), `container_ips`, `ssh_commands` |

## Behaviour to know

- **Keys.** Creating a container writes `~/.ssh/<hostname>_id_ed25519` and
  `.pub` on the machine that runs the apply, so new hosts are created from
  the laptop. The private keys are also in the state.
- **Root password and SSH keys** are used only at creation. Later changes are
  ignored, because the provider would replace the container.
- **IP, gateway, DNS and hostname** changes are applied in place and restart a
  running container.
- **Destroying** is blocked by `prevent_destroy`; removing a host is the
  decommission procedure.
- **Features** (`nesting`, `fuse`, `keyctl`, `mount`) apply to unprivileged
  containers only. Through the API token, Proxmox accepts only `nesting`; the
  others need `root@pam`.
- `ssh_commands` logs in as `maintainer`, which exists after
  `make -C ansible host-bootstrap HOST=<hostname>`.
