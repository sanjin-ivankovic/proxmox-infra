# Guest VMIDs come from the lxc and talos state, so a new or renumbered guest
# joins its backup job on the next apply of this unit. Only their outputs are
# read, never the rest of their state.
locals {
  r2_state = {
    bucket = "terraform-state"
    region = "auto"
    endpoints = {
      s3 = "https://04376f2b0f3e66492fef38704902782b.r2.cloudflarestorage.com"
    }
    profile = "r2-terraform"

    skip_credentials_validation = true
    skip_metadata_api_check     = true
    skip_region_validation      = true
    skip_requesting_account_id  = true
  }

  lxc_vmids   = sort([for host, c in data.terraform_remote_state.lxc.outputs.container_details : tostring(c.vmid)])
  talos_vmids = sort([for host, vm in data.terraform_remote_state.talos.outputs.ansible_info : tostring(vm.vmid)])
}

data "terraform_remote_state" "lxc" {
  backend = "s3"
  config  = merge(local.r2_state, { key = "lxc/terraform.tfstate" })
}

data "terraform_remote_state" "talos" {
  backend = "s3"
  config  = merge(local.r2_state, { key = "talos/terraform.tfstate" })
}
