# ============================================================================
# LXC Instance Module (bpg/proxmox)
# ============================================================================
# This module manages LXC containers on Proxmox VE using the bpg/proxmox
# provider. Supports both privileged and unprivileged containers with
# per-instance configuration overrides.
# ============================================================================

locals {
  ssh_key_path = pathexpand(var.ssh_key_directory)
}

# ── SSH Key Generation ───────────────────────────────────────────────────────
# Keys are generated within this module (same module as the container resource)
# to avoid the bpg/proxmox provider rejecting unknown values that cross module
# boundaries. This matches the official provider example.

resource "tls_private_key" "keys" {
  for_each  = var.instances
  algorithm = "ED25519"
}

resource "terraform_data" "write_ssh_keys" {
  for_each = var.instances

  input = each.key

  # A replaced key rewrites its files. triggers_replace would instead replace
  # this resource for every existing host, which apply:tofu refuses.
  lifecycle {
    replace_triggered_by = [tls_private_key.keys[each.key]]
  }

  provisioner "local-exec" {
    command = <<-EOT
      PRV="${local.ssh_key_path}/${each.key}_id_ed25519"
      PUB="${local.ssh_key_path}/${each.key}_id_ed25519.pub"
      printenv TF_SSH_PRIVATE_KEY > "$PRV"
      chmod 600 "$PRV"
      printenv TF_SSH_PUBLIC_KEY > "$PUB"
      chmod 644 "$PUB"
    EOT

    environment = {
      TF_SSH_PRIVATE_KEY = tls_private_key.keys[each.key].private_key_openssh
      TF_SSH_PUBLIC_KEY  = tls_private_key.keys[each.key].public_key_openssh
    }
  }

  # Destroy-time provisioners may only reference `self`, whose values come from
  # state — so the hostname is read from `self.output` (a plain string) and the
  # directory is left for the shell to expand. Referencing local.ssh_key_path or
  # each.key here is rejected at plan time; giving `input` a richer type breaks
  # destroys for resources whose state still holds the old string.
  provisioner "local-exec" {
    when       = destroy
    on_failure = continue
    command    = "rm -f ~/.ssh/${self.output}_id_ed25519 ~/.ssh/${self.output}_id_ed25519.pub"
  }
}

# ── LXC Container ───────────────────────────────────────────────────────────

resource "proxmox_virtual_environment_container" "container" {
  for_each = var.instances

  # Core Configuration
  vm_id     = each.value.vmid
  node_name = coalesce(each.value.target_node, var.target_node)

  description = "Managed by Terraform."

  # Unprivileged
  unprivileged = each.value.unprivileged

  # CPU Configuration
  cpu {
    cores = each.value.cores
  }

  # Memory
  memory {
    dedicated = each.value.memory
    swap      = each.value.swap
  }

  # Tags (bpg uses list natively)
  tags = sort(each.value.tags)

  # Startup
  started       = each.value.start
  start_on_boot = each.value.onboot

  # Container Features (only for unprivileged containers)
  dynamic "features" {
    for_each = each.value.unprivileged ? [1] : []
    content {
      fuse    = each.value.features.fuse
      keyctl  = each.value.features.keyctl
      mount   = compact([each.value.features.mount])
      nesting = each.value.features.nesting
    }
  }

  # Network Configuration
  network_interface {
    name        = "eth0"
    bridge      = var.default_bridge
    vlan_id     = each.value.tag > 0 ? each.value.tag : null
    mac_address = each.value.mac != "" ? each.value.mac : null
  }

  # Disk (rootfs)
  disk {
    datastore_id = coalesce(each.value.storage, var.default_storage)
    size         = each.value.disk_size
  }

  # NOTE: WireGuard workloads need /dev/net/tun, but it is
  # NOT passed through here. The bpg device_passthrough call — like LXC feature
  # flags beyond `nesting` — requires root@pam, which our non-root API token
  # can't use ("changing feature flags (except nesting) is only allowed for
  # root@pam"). For such hosts, add /dev/net/tun manually on the Proxmox host in
  # /etc/pve/lxc/<vmid>.conf:
  #   lxc.cgroup2.devices.allow: c 10:200 rwm
  #   lxc.mount.entry: /dev/net/tun dev/net/tun none bind,create=file

  # Initialization (hostname, IP, DNS, credentials)
  initialization {
    hostname = each.key

    ip_config {
      ipv4 {
        address = each.value.ip
        gateway = each.value.gw
      }
    }

    dynamic "dns" {
      for_each = each.value.nameserver != "" || each.value.searchdomain != "" ? [1] : []
      content {
        servers = each.value.nameserver != "" ? [each.value.nameserver] : null
        domain  = each.value.searchdomain != "" ? each.value.searchdomain : null
      }
    }

    user_account {
      password = var.password
      # Per-host generated key plus any shared keys from var.deploy_public_keys,
      # authorized on every host.
      keys = concat(
        [trimspace(tls_private_key.keys[each.key].public_key_openssh)],
        var.deploy_public_keys,
      )
    }
  }

  # Operating System
  # Per-instance `ostemplate` overrides the module-level default (var.ostemplate,
  # Debian). Empty string falls back to the default. `type` is derived from the
  # template name so Ubuntu containers (e.g. landscape) get the right OS family.
  operating_system {
    template_file_id = coalesce(each.value.ostemplate, var.ostemplate)
    type             = can(regex("ubuntu", coalesce(each.value.ostemplate, var.ostemplate))) ? "ubuntu" : "debian"
  }

  # Lifecycle Management
  lifecycle {
    create_before_destroy = false
    prevent_destroy       = true
    # Applying a changed IP, gateway, DNS server or hostname restarts the
    # container, and a restarted Vault stays sealed until it is unsealed.
    # user_account is used only at creation: changing it replaces the container.
    ignore_changes = [
      operating_system,
      initialization[0].user_account,
      disk[0].datastore_id,
      clone,
    ]
  }
}
