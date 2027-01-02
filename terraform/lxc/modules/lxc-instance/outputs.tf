# ============================================================================
# LXC Instance Module - Outputs
# ============================================================================

output "container_details" {
  description = "Simplified map of container details (VMID, IP, node, resources)"
  value = {
    for hostname, instance in proxmox_virtual_environment_container.container : hostname => {
      vmid        = instance.vm_id
      ip          = split("/", var.instances[hostname].ip)[0]
      cidr        = var.instances[hostname].ip
      gateway     = var.instances[hostname].gw
      tag         = try(var.instances[hostname].tag, 0)
      target_node = instance.node_name
      cores       = var.instances[hostname].cores
      memory      = var.instances[hostname].memory
      swap        = var.instances[hostname].swap
      tags        = instance.tags
      type        = "lxc"
    }
  }
}

output "container_ips" {
  description = "Map of hostnames to IP addresses (without CIDR)"
  value = {
    for hostname, inst in var.instances :
    hostname => split("/", inst.ip)[0]
  }
}

# ~ stays unexpanded, so the laptop and the CI runner (different home
# directories) produce the same outputs and neither sees the other's apply as
# drift.
output "ssh_key_paths" {
  description = "Map of hostnames to SSH key file paths (private and public)"
  value = {
    for hostname, _ in var.instances :
    hostname => {
      private = "${var.ssh_key_directory}/${hostname}_id_ed25519"
      public  = "${var.ssh_key_directory}/${hostname}_id_ed25519.pub"
    }
  }
}
