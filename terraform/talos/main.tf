# ============================================================================
# Talos VMs - Main Configuration
# ============================================================================
# This configuration manages Talos Linux VM deployment on Proxmox.
# Talos VMs boot from ISO and are managed via API (talosctl), not SSH.
# ============================================================================

# ============================================================================
# Local Variables
# ============================================================================

locals {
  # Map instances by hostname for easier lookups
  instances_map = {
    for inst in var.talos_instances :
    inst.hostname => inst
  }
}

# ============================================================================
# Talos VM Deployment Module
# ============================================================================

module "talos" {
  source = "./modules/vm-talos"
  count  = length(var.talos_instances) > 0 ? 1 : 0

  # VM instances
  instances = local.instances_map

  # Infrastructure defaults
  target_node     = var.target_node
  default_storage = var.default_storage
  default_bridge  = var.default_bridge

  # Talos-specific configuration
  talos_iso_storage = var.talos_iso_storage
  talos_iso_file    = var.talos_iso_file
}
