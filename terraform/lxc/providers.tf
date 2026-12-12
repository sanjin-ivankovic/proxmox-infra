terraform {
  required_version = ">= 1.10.0"

  required_providers {
    proxmox = {
      source  = "bpg/proxmox"
      version = "~> 0.125"
    }

    tls = {
      source  = "hashicorp/tls"
      version = "~> 4.1"
    }

    local = {
      source  = "hashicorp/local"
      version = "~> 2.5"
    }
  }
}

# The SSH agent covers the bpg operations the API token cannot do.
provider "proxmox" {
  endpoint  = replace(var.proxmox_api_url, "/api2/json", "")
  api_token = "${var.proxmox_api_token_id}=${var.proxmox_api_token_secret}"
  insecure  = true

  ssh {
    agent = true
  }
}
