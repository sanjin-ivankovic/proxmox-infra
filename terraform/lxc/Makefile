# LXC service hosts. Targets: make help (recipes in ../Makefile.common and
# ../Makefile.hosts).
HOST_RESOURCE   := module.lxc[0].proxmox_virtual_environment_container.container
IMPORT_TYPE     := lxc
IMPORT_TARGET   := import-lxc
REIMPORT_TARGET := reimport-lxc

include ../Makefile.common
include ../Makefile.hosts

.PHONY: ssh-commands
ssh-commands: ## Print the SSH command for every host
	@$(TOFU) output -json ssh_commands | jq -r '.[]'
