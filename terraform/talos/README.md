# terraform/talos — Talos Kubernetes VMs

<!-- markdownlint-disable MD013 -->

Creates the Talos VMs on Proxmox VE with the
[`bpg/proxmox`](https://search.opentofu.org/provider/bpg/proxmox/latest)
provider: hardware, disks, network card and boot ISO. Everything inside the
VMs (machine configs, bootstrap, upgrades, kubeconfig) is driven by
`make -C ansible/talos`. Workflows and troubleshooting:
[docs/TERRAFORM.md](../../docs/TERRAFORM.md). Targets: `make help`.

## Files

| Path | Contents |
| --- | --- |
| `instances/talos.auto.tfvars` | One entry per VM: VMID, IP, MAC, sizing, `talos_role` |
| `variables.tf` | The entry's fields, defaults and validation; the ISO's storage and file name |
| `main.tf` | Passes the entries, keyed by hostname, to the module |
| `modules/vm-talos/` | The VM |
| `outputs.tf` | `ansible_info` (its VMIDs are read by [`backup`](../backup/)), `vm_details`, `vm_ips`, summaries |

## New cluster

1. Upload the Talos ISO to the Proxmox storage `local` as
   `nocloud-amd64.iso` (`talos_iso_storage`, `talos_iso_file`).
2. `make plan`, then `make apply`.
3. `make -C ansible/talos deploy-full` generates the machine configs, applies
   them, bootstraps the cluster and verifies it.

## Behaviour to know

- **The IP is not set here.** `ip` and `gw` only feed the outputs. A node gets
  its address from its patch in `ansible/talos/patches/nodes/`, and
  `scripts/check_ips.py` fails when the two differ.
- **`disk_size`** changes are applied as an online grow.
- **Ignored after creation:** network card, BIOS, machine type, EFI disk, ISO,
  VGA and serial device (`ignore_changes` in the module). A changed `mac` or
  VLAN `tag` therefore shows no plan.
- **Destroying** is blocked by `prevent_destroy`.
- **OS and Kubernetes versions** are not here: `make -C ansible/talos upgrade-talos`
  and `upgrade-k8s`.
