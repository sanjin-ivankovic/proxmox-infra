# Ansible Roles

<!-- markdownlint-disable MD013 MD060 -->

Roles for the proxmox-infra playbooks. Every role ships a
`meta/argument_specs.yml`, so inputs are type-validated at the start of
execution.

## Role Index

| Role | Description | Host needs first |
| --- | --- | --- |
| `common_system` | System packages, APT, timezone | — |
| `common_users` | Non-root user creation, sudo setup | `common_system` |
| `common_ssh` | SSH hardening (disable root, key-only) | `common_users` |
| `common_authorized_keys` | Extra SSH keys for a service account (the shared automation key) | `common_users` |
| `common_docker` | Docker CE installation and configuration | `common_system` |
| `os_patch` | Gated OS patching of one host: preflight, snapshot, apt, reboot, verify | — |
| `security_updates` | Daily Debian security updates and their metrics, for the hosts outside the patch waves | `monitoring_agent` |
| `komodo_core` | Komodo Core + FerretDB on the `komodo` LXC | `common_docker` |
| `komodo_periphery` | Komodo Periphery agent + per-host `[secrets]` | `common_docker` |
| `hashicorp_vault` | Vault host: lego Let's Encrypt certificate and renewal timer for `services/vault` | `common_docker` |
| `monitoring_agent` | node_exporter (9100) + cAdvisor (9338) for Prometheus, Alloy (12345) shipping logs to Loki; etcd backup age on semaphore | `common_docker` |
| `talos_cluster` | Talos read-only checks via talosctl (action dispatcher) | — |

No role pulls in another: every `meta/main.yml` has `dependencies: []`. The
playbooks set the order. `playbooks/hosts/bootstrap.yml` runs `common_system`,
`common_users` and `common_ssh`; `playbooks/hosts/configure.yml` runs
`common_system` and then `common_docker` on Docker hosts. Run
`make host-configure HOST=<host>` before a component role on a new host.

## Role Resolution

Playbooks reference roles by bare name, resolved from this directory by
`roles_path` in `ansible.cfg`:

```ini
roles_path = ./roles
```

## Argument validation

Each role's inputs are documented and validated in `meta/argument_specs.yml`.
Render a role's interface with:

```bash
ansible-doc -t role -r roles common_ssh   # from ansible/
```
