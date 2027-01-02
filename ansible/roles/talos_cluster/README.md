# Talos Cluster Role

Checks and etcd snapshots for the Talos cluster. Every task runs on the
control machine through `talosctl` or a port probe; nothing changes the
cluster. Generating, applying and bootstrapping the machine configs is the
job of `ansible/playbooks/talos/`.

## Requirements

- `talosctl` on the control machine
- Network access to the Talos API (port 50000)
- The Talos inventory (`ansible/inventory/talos/`) with the groups
  `controlplane` and `workers`

## Actions

`talos_cluster_action` selects one:

| Action | What it does |
| --- | --- |
| `check_talosctl` (default) | Fails when `talosctl` is not installed |
| `check_configs` | Fails without a talosconfig (or kubeconfig) |
| `wait_for_api` | Waits for the Talos API on `talos_cluster_node_ip` |
| `health_check` | Runs `talosctl health` once for the whole cluster |

Four task files are used with `import_role` and `tasks_from`: two gates between
the nodes of a rolling upgrade or reboot, and two for etcd snapshots:

| Task file | What it does |
| --- | --- |
| `wait_longhorn_healthy` | Waits until every attached volume is healthy |
| `wait_etcd_healthy` | Waits until every etcd member answers |
| `etcd_snapshot` | Saves a compressed snapshot, then prunes |
| `etcd_prune` | Keeps the newest snapshots in one directory |

`etcd_snapshot` writes to `talos_config_dir/backups` and needs
`talos_cluster_snapshot_reason`; `etcd_prune` needs `talos_cluster_prune_dir`.

## Role Variables

| Variable | Default | Used by |
| --- | --- | --- |
| `talos_cluster_action` | `check_talosctl` | dispatcher |
| `talos_cluster_node_ip` | `""` | `wait_for_api` (required there) |
| `talos_cluster_api_port` | `50000` | `wait_for_api` |
| `talos_cluster_api_delay` | `20` | `wait_for_api`, seconds |
| `talos_cluster_api_timeout` | `300` | `wait_for_api`, seconds |
| `talos_cluster_check_kubeconfig` | `false` | `check_configs` |
| `talos_cluster_health_wait_timeout` | `5m` | `health_check` |
| `talos_cluster_health_fail` | `true` | `health_check` |
| `talos_cluster_snapshot_keep` | `14` | `etcd_prune` |

With `talos_cluster_health_fail: false` the check only registers
`talos_cluster_health_result`, and the caller decides.

Cluster facts are not role variables. The Talos and Kubernetes versions, the
VIP and the paths of the talosconfig and kubeconfig (`talos_config_file`,
`talos_kubeconfig_file`) come from the Talos inventory; the versions are in
`ansible/inventory/talos/group_vars/all/vars.yml`.

## Example

```yaml
- name: Wait for the Talos API
  ansible.builtin.include_role:
    name: talos_cluster
  vars:
    talos_cluster_action: wait_for_api
    talos_cluster_node_ip: "{{ ansible_host }}"
```

## Dependencies

None.
