# security_updates

Daily Debian security updates for the hosts outside the patch waves
(`os_patch_excluded_hosts`: `semaphore` and `vault`).

## What it does

- Installs `unattended-upgrades` and allows only the Debian security archive.
- Never reboots. An update that asks for a reboot raises `HostRebootRequired`.
- Never upgrades Docker: that restarts every container, which seals Vault and
  kills a running Semaphore task.
- Writes three metrics every 30 minutes for node_exporter:
  `security_updates_pending`,
  `security_updates_lists_refreshed_timestamp_seconds` and
  `security_updates_reboot_required`. The alerts are in argo-apps
  (`prometheusrule-hosts.yaml`, group `security-updates`).

A running service keeps the old copy of an upgraded library until it restarts.
Containers bring their own libraries, so image updates cover those.

## Still by hand

Docker, the other Debian updates, and the reboot. See the
[os_patch README](../os_patch/README.md#hosts-outside-the-waves).

## Run

```bash
make -C ansible security-updates ARGS=--check   # preview
make -C ansible security-updates [HOST=<name>]
```

The weekly Semaphore run `Hosts: Agents` applies the role too.

## Look at a host

```bash
sudo unattended-upgrade --dry-run --debug
sudo tail /var/log/unattended-upgrades/unattended-upgrades.log
```
