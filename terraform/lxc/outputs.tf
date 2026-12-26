# terraform/backup reads container_details from this unit's state.
output "container_details" {
  description = "VMID, address, node, sizing and tags per container"
  value       = length(var.lxc_instances) > 0 ? module.lxc[0].container_details : {}
}

output "container_ips" {
  description = "Hostname to IP address"
  value       = length(var.lxc_instances) > 0 ? module.lxc[0].container_ips : {}
}

# maintainer is the account host-bootstrap creates (`user` in
# ansible/inventory/group_vars/all); it also disables root SSH.
output "ssh_commands" {
  description = "SSH command per bootstrapped container"
  value = length(var.lxc_instances) > 0 ? {
    for hostname, ip in module.lxc[0].container_ips :
    hostname => "ssh -i ${module.lxc[0].ssh_key_paths[hostname].private} maintainer@${ip}"
  } : {}
}
