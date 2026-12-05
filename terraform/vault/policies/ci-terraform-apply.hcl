# GitLab CI apply:terraform (proxmox-infra, protected branches): applies the
# lxc, talos, backup and unifi units after scripts/terraform_ci.py has refused
# deletes, replaces and new LXC hosts.

# The ci-apply@pve API token and the read-write R2 key for the state bucket.
path "kv/data/ci/terraform-apply" {
  capabilities = ["read"]
}

# Unit inputs. Never kv/terraform/proxmox: that is the laptop's token.
path "kv/data/terraform/lxc" {
  capabilities = ["read"]
}
path "kv/data/terraform/backup" {
  capabilities = ["read"]
}
path "kv/data/terraform/unifi" {
  capabilities = ["read"]
}
