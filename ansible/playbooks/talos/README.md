# Talos Cluster Playbooks

API-driven playbooks for managing Talos Linux Kubernetes clusters.

## Overview

These playbooks manage Talos clusters using the `talosctl` CLI and API,
**not SSH**. All operations are performed via the Talos API using
certificate-based authentication.

## Prerequisites

- `talosctl` installed: `brew install siderolabs/tap/talosctl`
- `ansible` installed
- Proxmox VMs created (via OpenTofu) with Talos ISO
- Inventory file generated from OpenTofu

## Playbook Execution Order

1. **01-generate-configs.yml** - Generate machine configs with patches and VIP
   - Generates cluster secrets separately (`talosctl gen secrets`)
   - Applies machine config patches (common, controlplane, worker)
   - Configures Layer 2 VIP for HA control planes
2. **02-apply-configs.yml** - Push configs to nodes via Talos API
   - Auto-detects first boot (insecure mode) vs updates (authenticated mode)
   - One node at a time; a running cluster must be healthy before the next one
3. **03-bootstrap.yml** - Initialize etcd and Kubernetes cluster
   - Applies system:node-reader RBAC immediately after bootstrap
4. **04-configure-workload-tiers.yml** - Label worker nodes and apply
   PriorityClasses
   - All workers: `node-role.kubernetes.io/worker` (equal, no taints)
5. **05-verify.yml** - Verify cluster health and readiness
6. **06-diagnostics.yml** - Collect comprehensive diagnostics to
   timestamped reports
   - Includes dmesg, etcd status, members, service status
   - Saves to `talos/diagnostics/<timestamp>/`
7. **07-upgrade-talos.yml** - Upgrade Talos OS version (rolling)
   - Drains each node before upgrading it; a failed drain stops the run
   - Uncordons after successful upgrade
8. **08-upgrade-k8s.yml** - Upgrade the control plane and kubelets
9. **09-reboot.yml** - Rolling reboot via Talos API
   - Drains each node before rebooting it; a failed drain stops the run
   - Uncordons after successful reboot
10. **10-shutdown.yml** - Graceful cluster shutdown
    - Stops the pods that use volumes and waits for Longhorn to detach them
    - Powers off the workers first, then the control planes
    - Leaves the workers cordoned; `11-startup.yml` uncordons them
11. **11-startup.yml** - Start VMs via Proxmox API and verify cluster
    - Control planes start first (establish quorum), then workers
12. **12-health-check.yml** - Comprehensive health validation
    - Fails if a check fails, after printing all of them
13. **13-reset.yml** - **DESTRUCTIVE** Reset cluster to maintenance mode
    - Requires confirmation
    - Wipes all Kubernetes and etcd data
    - Requires re-apply and re-bootstrap

Not part of the sequence:

- **deploy.yml**, **operate.yml**, **lifecycle.yml** - Import the numbered
  playbooks by tag (`make run-tags PB=operate TAGS=diagnostics`)
- **etcd-backup.yml** - Snapshot etcd into `talos/configs/backups/`
  (Semaphore runs it nightly)

## Quick Start

```bash
cd ansible/talos

# 1. Generate machine configurations
make generate-configs

# 2. Apply configs to nodes (pushes via API)
make apply-configs

# 3. Bootstrap Kubernetes cluster
make bootstrap

# 4. Label worker nodes and apply PriorityClasses
make configure-tiers

# 5. Verify cluster health
make verify
```

## How these playbooks operate

Talos is an immutable, API-driven OS — there is no SSH and no package
manager on the nodes. Everything goes through `talosctl` against the
Talos API. Practically:

- **Access** — `talosctl` (mTLS with the cluster PKI in `talosconfig`),
  not SSH.
- **Config application** — `talosctl apply-config`, not `copy` /
  `template` / `lineinfile`.
- **Service management** — none from Ansible; everything is part of the
  immutable machine config.
- **Logs** — `talosctl logs <service>` via the API.
- **Reboots** — `talosctl reboot` via the API.
- **Package management** — none; you upgrade the OS by rolling a new
  Talos image with `talosctl upgrade`.

The retired K3s playbooks (which used SSH + apt + systemd) are archived under
[`.archive/ansible/k3s-on-proxmox/`](../../../.archive/ansible/k3s-on-proxmox/).

## Configuration Files

Generated in `talos/configs/` (gitignored):

- **secrets.yaml** - Cluster PKI and identity (keep secure!)
  - Generated once with `talosctl gen secrets`
  - Allows config regeneration without losing cluster identity
- **talosconfig** - Talos API credentials (like ~/.kube/config for talosctl)
- **controlplane.yaml** - Control plane node configuration (with VIP + patches)
- **worker.yaml** - Worker node configuration (with patches)
- **kubeconfig** - Kubernetes config (generated after bootstrap)

## Machine Config Patches

Located in `talos/patches/` (version controlled):

- **common.yaml** - Applied to all nodes
  - Install disk configuration
  - Kernel modules (iSCSI for Longhorn)
  - Sysctls (inotify limits)
  - Time servers
  - KubePrism for reliable localhost K8s API
- **controlplane.yaml** - Applied to control planes only
  - **Layer 2 VIP** configuration (`10.140.0.40`)
  - etcd metrics
  - API server audit logging
  - Additional certificate SANs
- **worker.yaml** - Applied to workers only
  - Kubelet eviction thresholds
  - Max pods per node

## High Availability Setup

- **Control Plane VIP**: `10.140.0.40` (Layer 2)
  - Automatically announces from one CP at a time via gratuitous ARP
  - Endpoint: `https://10.140.0.40:6443`
  - Configured via machine patches
- **3 Control Planes**: etcd quorum and API HA
- **3 Workers**: Distributed workload execution

## Common Commands

```bash
# Generate configs
make generate-configs

# Apply to nodes
make apply-configs

# Bootstrap cluster
make bootstrap

# Get kubeconfig
make kubeconfig
export KUBECONFIG=$(pwd)/configs/kubeconfig

# Verify cluster
make verify

# Collect diagnostics
make diagnostics

# Upgrade Talos
make upgrade-talos  # Will prompt for version

# Upgrade Kubernetes (after Talos)
make upgrade-k8s  # Will prompt for version

# Reboot cluster
make reboot

# Shutdown cluster
make shutdown

# Start cluster after shutdown
make startup

# Reset cluster (DESTRUCTIVE - requires confirmation)
make reset

# View Talos dashboard (TUI)
make dashboard
```

## Operational Improvements

- **Graceful upgrades/reboots**: Automatically drains workloads with
  `kubectl drain` before disruptive operations, then uncordons after
  health checks
- **Ordered shutdown/startup**: No node powers off before every Longhorn
  volume is detached; workers go down before control planes, control planes
  start before workers (ensures proper quorum)
- **Enhanced diagnostics**: Collects dmesg, etcd status, members,
  service status, and saves to timestamped reports in
  `talos/diagnostics/`
- **Authenticated re-application**: Detects if nodes are already
  configured and uses authenticated mode instead of insecure mode for
  config updates
- **Shared role tasks**: Centralized talosctl checks, config
  validation, health checks, and API waits in the `talos_cluster` role
- **Proxmox API integration**: Startup playbook uses Proxmox REST API
  instead of relying on `pvesh` CLI (works from any machine)

## Accessing Talos Nodes

**No SSH!** All access via `talosctl`:

```bash
# Set talosconfig
export TALOSCONFIG=/path/to/ansible/talos/configs/talosconfig

# View logs
talosctl logs -f --nodes 10.140.0.41

# Get system info
talosctl health --nodes 10.140.0.41
talosctl version --nodes 10.140.0.41

# Read files
talosctl read /proc/meminfo --nodes 10.140.0.41

# Interactive dashboard
talosctl dashboard --nodes 10.140.0.41

# List containers
talosctl containers --nodes 10.140.0.41
```

## Inventory Structure

```text
all:
  children:
    talos_cluster:
      children:
        control_planes:
          hosts:
            talos-cp-1:
              ansible_host: 10.140.0.41
              # No ansible_user or SSH key!
        workers:
          hosts:
            talos-worker-1:
              ansible_host: 10.140.0.51
```

## Troubleshooting

### Issue: talosctl not found

```bash
brew install siderolabs/tap/talosctl
```

### Issue: Connection refused

- Verify VMs are running in Proxmox
- Check network connectivity: `ping 10.140.0.41`
- Verify Talos API port 50000 is accessible

### Issue: Invalid credentials

- Regenerate configs: `make generate-configs`
- Reapply to nodes: `make apply-configs`

### Issue: Bootstrap fails

- Ensure only ONE control plane node is bootstrapped
- Check etcd port 2379 is accessible between control planes
- Verify no firewalls blocking cluster communication

## Further Reading

- [Talos Documentation](https://www.talos.dev/latest/)
- [talosctl Reference](https://www.talos.dev/latest/reference/cli/)
- [Talos API](https://www.talos.dev/latest/reference/api/)
