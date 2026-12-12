# GitLab CI drift:terraform (proxmox-infra, protected branches): plans the
# lxc, talos, backup and unifi units without changing anything.

# PVEAuditor API token and the read-only R2 key for the state bucket.
path "kv/data/ci/terraform-drift" {
  capabilities = ["read"]
}

# Unit inputs that reach resources, so a plan with other values would show
# false drift. Never kv/terraform/proxmox: that token can write.
path "kv/data/terraform/lxc" {
  capabilities = ["read"]
}
path "kv/data/terraform/backup" {
  capabilities = ["read"]
}
path "kv/data/terraform/unifi" {
  capabilities = ["read"]
}
