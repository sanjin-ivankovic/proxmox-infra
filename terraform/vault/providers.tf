terraform {
  required_version = ">= 1.10.0"

  required_providers {
    vault = {
      source  = "hashicorp/vault"
      version = "~> 5.13"
    }
  }
}

# Address and token come from VAULT_ADDR and VAULT_TOKEN (README,
# Credentials). The provider works with a 20-minute child token of the one
# given, so the login token never sits in state.
provider "vault" {}
