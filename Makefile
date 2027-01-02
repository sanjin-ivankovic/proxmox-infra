# ============================================================================
# Proxmox Infrastructure Root Makefile
# ============================================================================
#
# Entry point for common development tasks. For infrastructure-specific
# commands, use the sub-project Makefiles:
#
#   cd ansible/          && make help
#   cd terraform/<unit>/ && make help   (lxc, talos, unifi, backup, vault)
#
# ============================================================================

.PHONY: setup help lint test validate diagrams check-ips check-hosts komodo-deploy komodo-sync komodo-run

.DEFAULT_GOAL := help

# Color output
GREEN := \033[0;32m
BLUE  := \033[0;34m
NC    := \033[0m

help: ## Show this help message
	@echo "$(BLUE)Proxmox Infrastructure - Available Commands:$(NC)"
	@echo ""
	@grep -E '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  $(GREEN)%-20s$(NC) %s\n", $$1, $$2}'
	@echo ""
	@echo "$(BLUE)Sub-project Makefiles:$(NC)"
	@echo "  cd ansible/          && make help"
	@echo "  cd terraform/<unit>/ && make help   (lxc, talos, unifi, backup, vault)"
	@echo ""

setup: ## Install pre-commit hooks and development dependencies
	@echo "$(GREEN)Installing pre-commit hooks...$(NC)"
	@pre-commit install
	@pre-commit install --hook-type commit-msg
	@echo "$(GREEN)Done. Pre-commit hooks are now active.$(NC)"

lint: ## Run every pre-commit hook on the whole repo (it fixes whitespace and formatting)
	@pre-commit run --all-files

test: ## Run the script tests (CI test:scripts)
	@uv run -q --no-project --with pytest --with pytest-cov --with pyyaml --with requests pytest -p no:cacheprovider scripts/tests

validate: lint test ## Lint, script tests and playbook syntax
	@$(MAKE) -C ansible syntax-check

# Komodo by hand (km, configured in ~/.config/komodo/). GitOps Apply covers
# every push; these are for a deploy the sync cannot see, such as a changed
# secret value behind an unchanged [[NAME]]. Needs km 2.4.0 or newer: older ones
# exit 0 when the run fails.
komodo-deploy: ## Deploy one Komodo stack, fail if the deploy fails (usage: make komodo-deploy STACK=<name>)
	@test -n "$(STACK)" || { echo "STACK required: make komodo-deploy STACK=<name>"; exit 1; }
	@km execute --yes deploy-stack "$(STACK)"

komodo-sync: ## Run the proxmox-infra ResourceSync (komodo/*.toml), fail if it fails
	@km execute --yes run-sync proxmox-infra

komodo-run: ## Run a Komodo Procedure, fail if it fails (usage: make komodo-run PROC="Redeploy Images")
	@test -n "$(PROC)" || { echo 'PROC required: make komodo-run PROC="<name>"'; exit 1; }
	@km execute --yes run-procedure "$(PROC)"

check-ips: ## Check that hand-written host IPs match the Terraform tfvars
	@python3 scripts/check_ips.py

check-hosts: ## Check that every LXC is in Komodo, DNS, a patch wave, the snapshot and known_hosts ([HOST=<name>])
	@python3 scripts/check_hosts.py $(HOST)

# One SVG per page of docs/diagrams/network.drawio, embedded by docs/NETWORK.md.
# Needs the draw.io desktop app (brew install --cask drawio).
DIAGRAM_PAGES := 1-physical 2-zones 3-dns-dhcp 4-exposure

diagrams: ## Export docs/diagrams/network.drawio pages to SVG
	@for page in $(DIAGRAM_PAGES); do \
		drawio --export --format svg --embed-svg-fonts false --theme light --page-index $${page%%-*} \
			--output docs/diagrams/network-$$page.svg docs/diagrams/network.drawio >/dev/null 2>&1 || exit 1; \
		echo >> docs/diagrams/network-$$page.svg; \
		echo "  docs/diagrams/network-$$page.svg"; \
	done
