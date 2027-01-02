# Ansible Role: common_system

Prepares Debian 13+ or Ubuntu 24+ systems with essential packages and
system configuration. Optimized for LXC containers and VMs.

## Requirements

- Ansible, minimum version in
  [`CONTRIBUTING.md`](../../../CONTRIBUTING.md#prerequisites)
- Debian 13+ or Ubuntu 24.04+
- Root or sudo access
- Network connectivity (optional)

## Dependencies

- `community.general` collection (for the capabilities and timezone
  modules)

## Role Variables

<!-- markdownlint-disable MD013 -->

| Variable                                | Description                         | Default          |
| --------------------------------------- | ----------------------------------- | ---------------- |
| `common_system_network_check_enabled`   | Check network before operations     | `true`           |
| `common_system_network_check_host`      | Host for connectivity check         | `deb.debian.org` |
| `common_system_network_check_timeout`   | Network check timeout (seconds)     | `3`              |
| `common_system_debian_version_min`      | Minimum Debian version              | `13`             |
| `common_system_ubuntu_version_min`      | Minimum Ubuntu version              | `24`             |
| `common_system_supported_distributions` | Accepted distributions              | See defaults     |
| `common_system_apt_upgrade`             | Run a full APT upgrade              | `false`          |
| `common_system_apt_upgrade_strategy`    | APT upgrade strategy                | `dist`           |
| `common_system_apt_cache_valid_time`    | APT cache validity (seconds)        | `3600`           |
| `common_system_apt_install_recommends`  | Install recommended packages        | `false`          |
| `common_system_apt_force_apt_get`       | Force apt-get over aptitude         | `true`           |
| `common_system_required_packages`       | Required packages list              | See defaults     |
| `common_system_install_optional`        | Install optional packages           | `false`          |
| `common_system_optional_packages`       | Optional packages (tmux, git, wget) | See defaults     |
| `common_system_enable_ping_capability`  | Enable ping for non-root users      | `true`           |
| `common_system_configure_timezone`      | Configure system timezone           | `false`          |
| `common_system_timezone`                | Timezone name                       | `UTC`            |

<!-- markdownlint-enable MD013 -->

## Example Playbook

```text
- hosts: all
  become: true
  roles:
    - role: common_system
      vars:
        common_system_install_optional: true
        common_system_configure_timezone: true
        common_system_timezone: "America/New_York"
```

## Tags

- `always` - Validation and network checks
- `packages` - Package management (update, install)
- `update` - APT update and upgrade only
- `install` - Package installation only
- `optional` - Optional packages
- `capabilities` - System capabilities configuration
- `timezone` - Timezone configuration
- `security` - Security-related tasks

## Features

1. **OS Validation** - Ensures Debian 13+ or Ubuntu 24+
2. **Network Check** - Verifies connectivity before operations (optional)
3. **Package Management** - Installs core + optional packages with retry logic
4. **Ping Capability** - Allows non-root users to ping
5. **Timezone Config** - Optional timezone configuration

## Notes

- Designed for Debian 13+ and Ubuntu 24+ (modern systems)
- Excludes deprecated `apt-transport-https` package
- The network check is a TCP connect to port 443 of
  `common_system_network_check_host`. A public resolver such as `1.1.1.1` is a
  bad target: the managed VLANs block it.
- All operations are idempotent

## License

MIT
