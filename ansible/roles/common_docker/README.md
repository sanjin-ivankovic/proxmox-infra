# Ansible Role: common_docker

Installs and configures Docker Engine with Docker Compose plugin for Debian
13+ and Ubuntu 24+. Optimized for production LXC containers and VMs.

## Requirements

- Ansible, minimum version in
  [`CONTRIBUTING.md`](../../../CONTRIBUTING.md#prerequisites)
- Debian 13+ or Ubuntu 24.04+
- Root or sudo access
- Network connectivity (for Docker repository access)
- User variable must be set (for group membership)

## Dependencies

- The system baseline: `configure.yml` runs `common_system` before this role
  (no `meta` dependency)

## Role Variables

### Core Configuration

<!-- markdownlint-disable MD013 -->

| Variable                      | Description                          | Default               |
| ----------------------------- | ------------------------------------ | --------------------- |
| `common_docker_dir`           | Base directory for Docker containers | `/srv/docker`         |
| `common_docker_backup_dir`    | Directory for service backups        | `/srv/docker-backups` |
| `common_docker_create_readme` | Create README in Docker directory    | `true`                |
| `common_docker_test_run`      | Run hello-world test after install   | `false`               |

<!-- markdownlint-enable MD013 -->

### Docker Repository

<!-- markdownlint-disable MD013 -->

| Variable                             | Description           | Default                                       |
| ------------------------------------ | --------------------- | --------------------------------------------- |
| `common_docker_repo_url`             | Docker repository URL | Auto-detected from OS                         |
| `common_docker_distribution_release` | Distribution release  | `{{ ansible_facts['distribution_release'] }}` |

<!-- markdownlint-enable MD013 -->

### Docker Prune

A systemd timer that prunes unused images, build cache and labelled volumes.

<!-- markdownlint-disable MD013 -->

| Variable                           | Description                                       | Default              |
| ---------------------------------- | ------------------------------------------------- | -------------------- |
| `common_docker_prune_enabled`      | Install the timer; `false` removes it             | `false`              |
| `common_docker_prune_schedule`     | systemd `OnCalendar` expression, host time        | `Sun *-*-* 06:00:00` |
| `common_docker_prune_until`        | Prune only images and build cache older than this | `168h`               |
| `common_docker_prune_volume_label` | Volume label (`key=value`) to prune; empty: none  | `''`                 |

<!-- markdownlint-enable MD013 -->

### User Configuration

| Variable | Description                     | Default                  |
| -------- | ------------------------------- | ------------------------ |
| `user`   | Username to add to docker group | Required (from playbook) |

### Container Restart On Daemon Start

`common_docker_restart_containers_on_start` (default `[]`) is a list of
container names to `docker restart` via a `docker.service.d` drop-in whenever
dockerd (re)starts. Use it for Docker-out-of-Docker containers that bind-mount
the daemon socket file (e.g. the GitLab runner), which otherwise stay pinned to
the pre-upgrade socket inode after a Docker upgrade. Empty writes no drop-in.
See the DooD troubleshooting entry below.

## Example Playbook

```text
- hosts: all
  become: true
  roles:
    - role: common_docker
      vars:
        user: "maintainer"
        common_docker_dir: "/srv/docker"
        common_docker_test_run: true
```

## Tags

- `docker` - All Docker-related tasks
- `install` - Package installation
- `packages` - Package management
- `config` - Configuration tasks
- `users` - User group management
- `directories` - Directory structure setup
- `setup` - Initial setup tasks
- `aliases` - Bash alias deployment
- `verify` - Verification tasks
- `check` - Check operations

## Features

1. **Docker Engine Installation** - Installs Docker CE from official repository
2. **Docker Compose Plugin** - Includes Docker Compose v2 plugin
3. **Buildx Support** - Includes Docker Buildx for advanced builds
4. **Daemon Configuration** - Configures log rotation and storage driver
5. **User Group Management** - Adds user to docker group for non-root access
6. **Directory Structure** - Creates organized Docker directory structure
7. **Bash Aliases** - Deploys comprehensive Docker command aliases
8. **Service Override** - Configures systemd service override for containerd

## Daemon Settings

The role renders `/etc/docker/daemon.json` from
[`templates/daemon.json.j2`](templates/daemon.json.j2):

```json
{
  "log-driver": "json-file",
  "log-opts": { "max-size": "10m", "max-file": "3" },
  "storage-driver": "overlay2",
  "live-restore": true,
  "features": { "buildkit": true },
  "builder": { "gc": { "enabled": true, "defaultKeepStorage": "10GB" } }
}
```

- **Log rotation** — 10MB max, 3 files (30MB per container); prevents
  loud containers from filling the disk.
- **`overlay2`** — the modern storage driver, recommended for current
  kernels.
- **Live restore** — containers keep running across daemon restarts, so
  docker engine upgrades don't bounce services.
- **BuildKit** — next-gen builder; faster, parallel, better caching.
- **Builder GC** — keeps 10GB of build cache, prunes the rest
  automatically.

## Directory Structure

Creates the following structure:

```text
/srv/docker/
└── README.md  # optional, from templates/README.md.j2

/srv/docker-backups/  # common_docker_backup_dir
```

The deployed README describes `appdata/`, which the services create at deploy
time. Compose files are not stored here; Komodo deploys them from its own
checkout.

## Bash Aliases

Deploys comprehensive Docker aliases including:

- **Container Management**: `dps`, `dstop`, `drm`, `dexec`
- **Logs**: `dlogs`, `dlogsize`, `dips`
- **System Info**: `ddf`, `dinfo`
- **Cleanup**: `dprune`, `dprunevol`, `dprunesys`
- **Docker Compose**: `dcup`, `dcdown`, `dcrestart`, `dclogs`, `dcps`
- **Navigation**: `cds`, `cdservice`

## Notes

- Designed for Debian 13+ (Trixie) and Ubuntu 24+ (Noble)
- Uses official Docker repository with GPG key verification
- User must be set in playbook vars or group_vars
- Docker daemon configuration uses template:
  [templates/daemon.json.j2](templates/daemon.json.j2)
- Systemd override configured for containerd socket path
- All operations are idempotent
- Docker service enabled and started automatically

## Troubleshooting

### Docker installation fails

Check repository access and GPG key:

```bash
curl -fsSL https://download.docker.com/linux/debian/gpg
apt update
```

### User cannot run Docker commands

Verify user is in docker group:

```bash
groups $USER
```

If not, log out and back in, or run:

```bash
newgrp docker
```

### Docker daemon not starting

Check systemd status:

```bash
systemctl status docker
journalctl -u docker -n 50
```

### Permission denied errors

Ensure user is in docker group and has logged out/in:

```bash
usermod -aG docker $USER
```

### DooD container: "Cannot connect to the Docker daemon" after a Docker upgrade

A container that bind-mounts `/var/run/docker.sock` (Docker-out-of-Docker, e.g.
the GitLab runner) pins the socket's inode at start time. Upgrading or
restarting Docker recreates the socket at a new inode, so the long-lived
container keeps talking to the old, unlinked one. Confirm by comparing inodes:

```bash
stat -c %i /var/run/docker.sock                       # host (live)
docker exec <container> stat -c %i /var/run/docker.sock  # differs = stale
```

Fix immediately with `docker restart <container>`. To prevent recurrence, list
the container in `common_docker_restart_containers_on_start` (host_vars) so the
role writes a `docker.service.d` drop-in that restarts it after every dockerd
start.

### Docker Compose not found

Verify plugin installation:

```bash
docker compose version
```

If missing, reinstall:

```bash
apt install docker-compose-plugin
```

## License

MIT
