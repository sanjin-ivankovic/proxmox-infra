# State in Cloudflare R2, read with the AWS profile r2-terraform
# (docs/TERRAFORM.md). use_lockfile is OpenTofu's S3-native lock, a
# conditional PUT that R2 supports; it needs tofu >= 1.10.
terraform {
  backend "s3" {
    bucket = "terraform-state"
    key    = "backup/terraform.tfstate"
    region = "auto"
    endpoints = {
      s3 = "https://04376f2b0f3e66492fef38704902782b.r2.cloudflarestorage.com"
    }
    profile = "r2-terraform"

    skip_credentials_validation = true
    skip_metadata_api_check     = true
    skip_region_validation      = true
    skip_requesting_account_id  = true
    use_lockfile                = true
  }
}
