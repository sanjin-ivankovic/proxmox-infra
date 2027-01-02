# Ansible Role: komodo_periphery

<!-- markdownlint-disable MD013 MD060 -->

Installs the [Komodo](https://komo.do) **Periphery** agent (binary + systemd
unit) on a Docker host and renders `/etc/komodo/periphery.config.toml`. The
agent is what Komodo Core drives to deploy docker-compose stacks on this host.

## Requirements

- Debian 13+ / Ubuntu 24.04+, root or sudo
- Komodo Core reachable (its public key in `komodo_core_public_key`)

## Dependencies

None in `meta`. Needs Docker Engine and the compose plugin, which
`playbooks/hosts/configure.yml` installs (`common_docker`); `tasks/preflight.yml`
stops the run on a host without Docker.

## Role Variables

| Variable                            | Description                                              | Default            |
| ----------------------------------- | ------------------------------------------------------- | ------------------ |
| `komodo_periphery_version`          | Release to install (no `v` prefix)                      | See `defaults/main.yml` |
| `komodo_periphery_root_dir`         | Agent root directory                                    | `/etc/komodo`      |
| `komodo_periphery_port`             | Inbound listener port                                   | `8120`             |
| `komodo_periphery_bind_ip`          | Listener bind address                                   | `[::]`             |
| `komodo_periphery_ssl_enabled`      | Serve over HTTPS                                         | `true`             |
| `komodo_periphery_allowed_ips`      | IPs allowed to connect (Core only)                      | `["10.140.0.14"]`   |
| `komodo_periphery_core_public_keys` | Core public key (v2 PKI)                                | `komodo_core_public_key` |
| `komodo_periphery_secrets`          | Host-local `[secrets]` map exposed as `[[NAME]]`        | `{}`               |
| `komodo_periphery_service_name`     | systemd unit name                                       | `periphery`        |

## Secrets model

Real secrets live **only** on the host, in the `[secrets]` table — never sent to
Komodo Core. Set them per host from Vault:

```yaml
# host_vars/bitwarden.yml
komodo_periphery_secrets:
  BW_DB_PASSWORD: "{{ kv_bitwarden.db_password }}"
```

Reference them from a stack's env as `[[BW_DB_PASSWORD]]`. Non-secret pins
(image tags, `TZ`, paths) are Komodo Variables (`[[NAME]]`) declared in the
`komodo/` Resource-Sync TOML in the proxmox-infra repo.

## Usage

```bash
make -C ansible periphery-install HOST=<host>
```
