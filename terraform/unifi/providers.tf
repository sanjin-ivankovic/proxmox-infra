terraform {
  required_version = ">= 1.10.0"

  required_providers {
    unifi = {
      source  = "filipowm/unifi"
      version = "~> 1.1"
    }
  }
}

provider "unifi" {
  api_url = var.unifi_api_url
  api_key = var.unifi_api_key

  # The UCG Max serves a self-signed certificate on its management address.
  allow_insecure = true
}
